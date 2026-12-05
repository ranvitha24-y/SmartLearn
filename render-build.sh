#!/usr/bin/env bash
set -eu

: "${SMARTLEARN_API_URL:?Render must provide the API service URL}"
mkdir -p dist/css dist/js
cp ./*.html dist/
cp css/style.css dist/css/
cp js/app.js js/data.js dist/js/
printf 'window.SMARTLEARN_API_BASE_URL = "%s";\n' "${SMARTLEARN_API_URL%/}" > dist/js/render-config.js
