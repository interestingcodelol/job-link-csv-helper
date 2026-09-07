"""Check public ATS posting membership. Absence does not establish a closed role."""
import datetime
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

LIMIT_BYTES = 8_000_000
TOKEN = re.compile(r'^[A-Za-z0-9_-]{1,100}$')
UUID = re.compile(r'^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$')


class Unverifiable(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise Unverifiable('API redirect was not followed')


def identify(url):
    if not isinstance(url, str) or len(url) > 2000:
        raise ValueError('Provide a public ATS posting URL, at most 2000 characters')
    p = urllib.parse.urlsplit(url)
    if p.scheme != 'https' or p.username or p.password or p.port not in (None, 443):
        raise ValueError('Only HTTPS posting URLs without credentials are supported')
    parts = p.path.strip('/').split('/')
    host = p.hostname
    if host in ('boards.greenhouse.io', 'job-boards.greenhouse.io', 'boards.eu.greenhouse.io', 'job-boards.eu.greenhouse.io'):
        if len(parts) not in (3, 4) or parts[1] != 'jobs' or not parts[2].isdigit() or (len(parts) == 4 and parts[3] != 'application'):
            raise ValueError('Expected a Greenhouse board/jobs/posting-id URL')
        provider = 'greenhouse_eu' if '.eu.' in host else 'greenhouse'
        board, posting = parts[0], parts[2]
    elif host in ('jobs.lever.co', 'jobs.eu.lever.co', 'jobs.ashbyhq.com'):
        if len(parts) not in (2, 3) or not UUID.fullmatch(parts[1]) or (len(parts) == 3 and parts[2] not in ('apply', 'application')):
            raise ValueError('Expected an ATS board/posting-UUID URL')
        provider = 'ashby' if host == 'jobs.ashbyhq.com' else ('lever_eu' if '.eu.' in host else 'lever')
        board, posting = parts[:2]
        posting = posting.lower()
    elif host == 'jobs.smartrecruiters.com':
        # Some exports accidentally retain the API-only /postings/ segment.
        # Recover identity from that explicit shape, never infer expiry from its HTTP status.
        if len(parts) == 3 and parts[1] == 'postings':
            board, value = parts[0], parts[2]
        elif len(parts) == 2:
            board, value = parts
        else:
            raise ValueError('Expected a SmartRecruiters company/posting-id URL')
        match = re.fullmatch(r'([0-9]{1,30})(?:-[^/]+)?', value, re.ASCII)
        if not match:
            raise ValueError('Expected a numeric SmartRecruiters posting identifier')
        provider, posting = 'smartrecruiters', match.group(1)
    else:
        raise ValueError('Supported hosts: Greenhouse, Lever, Ashby and SmartRecruiters public job boards')
    if not TOKEN.fullmatch(board):
        raise ValueError('Invalid board identifier')
    return provider, board, posting


class WorkBudget:
    """Bound requests and bytes independently of the customer's event charge cap."""
    def __init__(self, max_requests=120, max_bytes=32_000_000, seconds=45, clock=time.monotonic):
        self.max_requests, self.max_bytes = max_requests, max_bytes
        self.clock, self.deadline = clock, clock() + seconds
        self.requests, self.bytes = 0, 0
        self.stop_reason = None

    def check(self):
        if self.stop_reason:
            raise Unverifiable(self.stop_reason)
        if self.clock() >= self.deadline:
            self.stop_reason = 'Run work deadline reached; posting status is unknown'
            raise Unverifiable(self.stop_reason)

    def begin(self):
        self.check()
        if self.requests >= self.max_requests or self.bytes >= self.max_bytes:
            self.stop_reason = 'Run request or response-byte limit reached; posting status is unknown'
            raise Unverifiable(self.stop_reason)
        self.requests += 1

    def consume(self, count):
        self.bytes += count
        if self.bytes > self.max_bytes:
            self.stop_reason = 'Run response-byte limit reached; posting status is unknown'
            raise Unverifiable(self.stop_reason)
        self.check()

    def telemetry(self):
        return {'providerRequests': self.requests, 'responseBytesRead': self.bytes,
                'workLimitReason': self.stop_reason}


def fetch_json(url, budget=None):
    # URLs are assembled only from fixed provider endpoints and validated tokens.
    request = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'ClearSignalJobVerifier/0.1'})
    if budget:
        budget.begin()
    try:
        timeout = min(12, max(.001, budget.deadline-budget.clock())) if budget else 12
        with urllib.request.build_opener(NoRedirect).open(request, timeout=timeout) as response:
            chunks, size = [], 0
            while True:
                if budget: budget.check()
                remaining = LIMIT_BYTES-size
                if budget: remaining = min(remaining, budget.max_bytes-budget.bytes)
                # One extra byte detects overflow. read1 avoids waiting to fill a large buffer.
                chunk = response.read1(min(65_536, remaining+1))
                if not chunk: break
                size += len(chunk)
                if budget: budget.consume(len(chunk))
                if size > LIMIT_BYTES:
                    raise Unverifiable('API response exceeds safety limit')
                chunks.append(chunk)
            return json.loads(b''.join(chunks))
    except urllib.error.HTTPError as e:
        raise Unverifiable(f'Provider returned HTTP {e.code}; posting status is unknown') from None
    except (OSError, UnicodeError, json.JSONDecodeError) as e:
        raise Unverifiable(f'Provider response unavailable or invalid ({type(e).__name__})') from None


def load_board(provider, board, fetch=fetch_json):
    if provider.startswith('greenhouse'):
        host = 'boards-api.eu.greenhouse.io' if provider.endswith('_eu') else 'boards-api.greenhouse.io'
        endpoint = f'https://{host}/v1/boards/{board}/jobs'
        data = fetch(endpoint)
        if not isinstance(data, dict) or not isinstance(data.get('jobs'), list):
            raise Unverifiable('Unexpected Greenhouse response schema')
        jobs = data['jobs']
        total = data.get('meta', {}).get('total') if isinstance(data.get('meta', {}), dict) else None
        if type(total) is not int or total != len(jobs):
            raise Unverifiable('Greenhouse response completeness could not be established')
    elif provider.startswith('lever'):
        host = 'api.eu.lever.co' if provider.endswith('_eu') else 'api.lever.co'
        endpoint = f'https://{host}/v0/postings/{board}'
        jobs = []
        for page in range(20):
            data = fetch(f'{endpoint}?mode=json&limit=100&skip={page * 100}')
            if not isinstance(data, list):
                raise Unverifiable('Unexpected Lever response schema')
            jobs.extend(data)
            if len(data) < 100:
                break
        else:
            raise Unverifiable('Lever pagination limit reached; no absence verdict issued')
    elif provider == 'ashby':
        endpoint = f'https://api.ashbyhq.com/posting-api/job-board/{board}'
        data = fetch(endpoint)
        if not isinstance(data, dict) or not isinstance(data.get('jobs'), list) or data.get('hasMore'):
            raise Unverifiable('Unexpected or incomplete Ashby response')
        jobs = data['jobs']
    elif provider == 'smartrecruiters':
        endpoint = f'https://api.smartrecruiters.com/v1/companies/{board}/postings'
        jobs, total = [], None
        for page in range(20):
            data = fetch(f'{endpoint}?limit=100&offset={len(jobs)}')
            if not isinstance(data, dict) or not isinstance(data.get('content'), list):
                raise Unverifiable('Unexpected SmartRecruiters response schema')
            count = data.get('totalFound')
            if (type(count) is not int or not 0 <= count <= 2000 or
                    type(data.get('offset')) is not int or data['offset'] != len(jobs) or
                    type(data.get('limit')) is not int or not 1 <= data['limit'] <= 100 or
                    len(data['content']) > data['limit']):
                raise Unverifiable('SmartRecruiters response completeness could not be established')
            if total is not None and count != total:
                raise Unverifiable('SmartRecruiters board changed during pagination')
            total = count
            jobs.extend(data['content'])
            if len(jobs) == total:
                break
            if not data['content'] or len(jobs) > total:
                raise Unverifiable('Incomplete SmartRecruiters pagination')
        else:
            raise Unverifiable('SmartRecruiters pagination limit reached; no absence verdict issued')
    else:
        raise Unverifiable('Unsupported provider')
    index = {}
    for job in jobs:
        if not isinstance(job, dict):
            raise Unverifiable('Malformed posting in board response')
        if provider == 'ashby':
            try:
                jp, jb, jid = identify(job.get('jobUrl'))
                if jp != provider or jb != board:
                    raise ValueError()
            except (ValueError, TypeError):
                raise Unverifiable('Ashby posting identity is missing or inconsistent') from None
        else:
            jid = job.get('id')
            if type(jid) not in (str, int) or not str(jid):
                raise Unverifiable('Missing posting identity in provider response')
            jid = str(jid).lower()
        if provider == 'smartrecruiters':
            company = job.get('company')
            if (not re.fullmatch(r'[0-9]{1,30}', jid, re.ASCII) or
                    not isinstance(company, dict) or company.get('identifier') != board):
                raise Unverifiable('SmartRecruiters posting identity is missing or inconsistent')
        if jid in index:
            raise Unverifiable('Duplicate posting identities; board may be incomplete')
        title = job.get('text') if provider.startswith('lever') else job.get('name') if provider == 'smartrecruiters' else job.get('title')
        categories = job.get('categories') or {}
        if provider.startswith('lever') and not isinstance(categories, dict):
            raise Unverifiable('Malformed location metadata in Lever response')
        location = categories.get('location') if provider.startswith('lever') else job.get('location')
        if isinstance(location, dict):
            location = location.get('fullLocation') or location.get('city') if provider == 'smartrecruiters' else location.get('name')
        index[jid] = {'title': title, 'location': location, 'listed': job.get('isListed', True)}
    return index, endpoint


def iter_verify(urls, fetch=fetch_json):
    if not isinstance(urls, list) or not 1 <= len(urls) <= 500:
        raise ValueError('jobUrls must contain between 1 and 500 URLs')
    parsed = []
    keys = set()
    for url in urls:
        try:
            identity = identify(url)
            parsed.append((identity, None))
            keys.add(identity[:2])
        except (ValueError, TypeError) as e:
            parsed.append((None, str(e)))
    if len(keys) > 20:
        raise ValueError('Maximum 20 distinct job boards per run')
    cache = {}
    for url, (identity, error) in zip(urls, parsed):
        # Preserve order but remove arbitrary query data from persisted input URLs.
        safe_url = None
        if isinstance(url, str):
            try:
                p = urllib.parse.urlsplit(url)
                if not p.username and not p.password:
                    safe_url = urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, '', ''))[:2000]
            except ValueError:
                pass
        row = {'inputUrl': safe_url, 'observedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'status': 'unsupported', 'reason': error}
        if identity:
            provider, board, posting = identity
            key = provider, board
            if key not in cache:
                try:
                    cache[key] = load_board(provider, board, fetch)
                except Unverifiable as e:
                    cache[key] = str(e)
            result = cache[key]
            row.update(provider=provider, board=board, postingId=posting)
            if provider == 'smartrecruiters':
                row.update(canonicalJobUrl=f'https://jobs.smartrecruiters.com/{board}/{posting}',
                           canonicalUrlBasis='Provider URL format; public page liveness is not separately checked',
                           inputUrlCorrection='Removed API-only postings path segment' if '/postings/' in urllib.parse.urlsplit(url).path else None)
            if isinstance(result, str):
                row.update(status='unknown', reason=result)
            else:
                index, endpoint = result
                row.update(sourceUrl=endpoint, boardPostingCount=len(index))
                if posting in index:
                    job = index[posting]
                    row.update(status='listed' if job['listed'] else 'unlisted', title=job['title'], location=job['location'], reason='Posting found in current employer API response')
                elif not index:
                    row.update(status='unknown', reason='Empty board response; absence is not conclusive')
                else:
                    row.update(status='not_listed', reason='Posting ID absent from current board response; this does not prove the role is closed or filled')
        yield row


def verify(urls, fetch=fetch_json):
    return list(iter_verify(urls, fetch))
