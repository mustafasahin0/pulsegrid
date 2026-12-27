# Internal browser service (Synthetics Phase 2a), extracted to its own
# package in Phase 9a (Rust migration cutover). Official Playwright
# Python image matching the pinned playwright version in
# requirements-browser.txt; runs as the image's default non-root user.
# Self-contained: app/ carries only the dependency closure the service
# imports (browser_service + core/{config,database,ssrf} + models).
# The frozen backend/app/browser_service copy is deleted in Phase 9b.
FROM mcr.microsoft.com/playwright/python:v1.66.1-noble

WORKDIR /app

COPY requirements-browser.txt .
RUN pip install --no-cache-dir -r requirements-browser.txt

COPY . .

EXPOSE 9000

CMD ["uvicorn", "app.browser_service.main:app", "--host", "0.0.0.0", "--port", "9000"]
