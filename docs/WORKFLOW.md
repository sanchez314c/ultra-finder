# Development Workflow

## Branching

```
main ─── stable release
  └── feature/<name>
  └── fix/<name>
  └── theme/<name>
```

## Development Cycle

1. Branch from `main`
2. Run `./run-source-linux.sh` for live testing
3. Make changes, test visually
4. Build with PyInstaller to verify packaging
5. Commit with conventional format
6. Open PR

## Testing

Manual visual testing (no automated test suite yet):

1. Launch app, verify all 9 themes render correctly
2. Test file operations: copy, move, paste across panels
3. Test Miller columns, dual pane, icon/list views
4. Test power tools: batch rename, folder sync, checksums
5. Verify session persistence (close and reopen)
6. Test keyboard shortcuts

## Release Process

1. Update version in `pyproject.toml` and `README.md`
2. Update `CHANGELOG.md`
3. Build: `./scripts/build-linux.sh`
4. Test built binary
5. Tag: `git tag v0.x.x`
6. Push: `git push origin main --tags`
7. Create GitHub release with tar.gz
