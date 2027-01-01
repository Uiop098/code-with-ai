# Releasing Code With AI

1. Update `VERSION` (e.g. `1.1.0`).
2. Commit `VERSION` to `master`.
3. Tag and push:
   ```bash
   git tag v1.1.0
   git push origin v1.1.0
   ```
4. `.github/workflows/release.yml` validates `VERSION == tag`, builds `code-with-ai-v<tag>.tar.gz` + `checksums.txt`, and publishes the GitHub Release.
