# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| 0.8.0   | Yes       |

## Security Considerations

### File System Access
UltraFinder has full read/write access to the filesystem as the running user. It does not request elevated privileges. File operations (copy, move, delete) are performed via rsync or Python's shutil.

### Extended Attributes
Color file tagging uses xattr (`user.ultrafinder.tags`). These are stored on the filesystem and are only accessible to the file owner.

### Network Locations
Network mounts (SMB, NFS, SFTP) are accessed via GVFS/GIO. UltraFinder reads mounted locations but does not manage credentials or establish connections.

### Embedded Terminal
The terminal panel spawns a real PTY shell with the user's default shell. It has the same privileges as any terminal emulator.

### No Telemetry
UltraFinder does not collect, transmit, or store any analytics or telemetry data.

## Reporting a Vulnerability

1. **Email**: software@jasonpaulmichaels.co
2. **GitHub**: Open a [security advisory](https://github.com/sanchez314c/ultrafinder/security/advisories/new)

Response time: within 48 hours. Do not open public issues for security vulnerabilities.
