## Platform status

| System | Status |
|---|---|
| Windows 10/11 | **Stable.** Tested by the author. |
| macOS 11+ | **Stable.** Tested by the author on a MacBook (Apple Silicon). |
| Linux | **Not tested on a real desktop.** Checked only by automated tests (virtual X11 display) and unit tests. It may work, but expect rough edges. **Help with testing is very welcome**: see [README_LINUX.md](https://github.com/soverenski/BatchMouse/blob/main/README_LINUX.md) and the [Linux test report](https://github.com/soverenski/BatchMouse/issues/new?template=linux_test_report.yml) form. |

## First launch

- **Windows:** unzip and run `BatchMouse.exe`. SmartScreen may warn because the build is not code-signed: *More info → Run anyway*.
- **macOS:** unzip and move `BatchMouse.app` to Applications. The first time, right-click → *Open*, or run `xattr -dr com.apple.quarantine BatchMouse.app`.
- **Linux:** unpack and run `./BatchMouse/BatchMouse`; `install_linux.sh` adds a menu entry.

Verify downloads with `SHA256SUMS.txt`. BatchMouse has no telemetry and is not affiliated with Pinterest.

---
