import type { NextRequest } from 'next/server';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

const hopHeaders = ['connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization', 'te', 'trailer', 'transfer-encoding', 'upgrade'];

function cleanHeaders(input: Headers) {
  const headers = new Headers(input);
  const connection = headers.get('connection');
  connection?.split(',').forEach(name => headers.delete(name.trim()));
  hopHeaders.forEach(name => headers.delete(name));
  return headers;
}

async function proxy(request: NextRequest) {
  let base: URL;
  try {
    base = new URL(process.env.STUDIO_API_BASE || 'http://127.0.0.1:8765');
    if (!['http:', 'https:'].includes(base.protocol) || !['127.0.0.1', '[::1]'].includes(base.hostname)
      || base.username || base.password || base.search || base.hash || base.pathname !== '/') throw new Error('Invalid backend');
  } catch {
    return Response.json({ detail: 'STUDIO_API_BASE must be a loopback HTTP origin (127.0.0.1 or ::1).' }, { status: 503 });
  }
  // Copy only the incoming API path/query. Neither query parameters nor redirects
  // may choose a different upstream, and Origin/cookie remain the caller's values.
  base.pathname = request.nextUrl.pathname;
  base.search = request.nextUrl.search;
  const headers = cleanHeaders(request.headers);
  headers.delete('host');
  headers.delete('content-length');
  headers.set('accept-encoding', 'identity');
  const hasBody = !['GET', 'HEAD'].includes(request.method);
  try {
    const upstream = await fetch(base, {
      method: request.method, headers, body: hasBody ? request.body : undefined,
      ...(hasBody ? { duplex: 'half' } : {}),
      cache: 'no-store', redirect: 'manual', signal: request.signal
    } as RequestInit);
    const responseHeaders = cleanHeaders(upstream.headers);
    // fetch transparently decodes content; a compressed-length header is invalid.
    responseHeaders.delete('content-encoding');
    responseHeaders.delete('content-length');
    const cookies = upstream.headers.getSetCookie();
    responseHeaders.delete('set-cookie');
    cookies.forEach(cookie => responseHeaders.append('set-cookie', cookie));
    if (responseHeaders.get('content-type')?.includes('text/event-stream')) responseHeaders.set('x-accel-buffering', 'no');
    return new Response(upstream.body, { status: upstream.status, statusText: upstream.statusText, headers: responseHeaders });
  } catch {
    return Response.json({ detail: 'Backend connection failed. Request outcome is unknown; refresh state before repeating a mutation.' }, { status: 502 });
  }
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE, proxy as HEAD, proxy as OPTIONS };
