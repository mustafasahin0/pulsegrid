/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  reactStrictMode: true,
  // Deliberately no headers function here: nginx is the only layer
  // emitting HTTP headers — see the baseline security-header block in
  // nginx/nginx.conf, enforced by test_issue209_http_security_headers.py.
  // The service worker and manifest no-cache policy lives in nginx as
  // exact-match locations with `expires off;` instead.
};

export default nextConfig;
