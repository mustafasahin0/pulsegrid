# Bake the PulseGrid reverse-proxy config into the image so the stack needs
# no host bind mounts (which macOS TCC blocks for ~/Downloads by default).
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/nginx.conf