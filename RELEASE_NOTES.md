# MarwanaOS 1.0.0-beta.1 Release Notes

**Release Date:** November 2026
**Platform:** Windows x64 (portable, no installation required)
**License:** Proprietary

---

## About This Release

This is the **first public beta** of MarwanaOS — a desktop environment built
specifically for mathematics teachers.

MarwanaOS provides a complete workspace with lesson planning, an interactive
whiteboard, math tools, classroom utilities, and a polished desktop experience,
all in a single portable Windows application.

## Highlights

### For Mathematics Teachers
- **Interactive Whiteboard** with an infinite canvas, drawing tools, geometric
  shapes, zoom, and pan. Perfect for live classroom demonstrations.
- **Math Studio** for focused mathematical work.
- **Lesson Planner** to organize your curriculum.
- **Teaching Library** to manage your educational resources.
- **Classroom Timer** for timed activities and exams.
- **Classroom Mode** for distraction-free presentations.

### Desktop Experience
- Full desktop shell with taskbar, start menu, and window management.
- **Command Palette** (Ctrl+Space) for quick application launch.
- **Notification Center** for system and application alerts.
- Customizable appearance with multiple themes.
- English and Dutch language support.

### Technical
- Portable: extract and run. No Python or other prerequisites.
- All user data stored locally in `%LOCALAPPDATA%\MarwanaOS`.
- Automatic update notifications at startup.
- Ed25519 signed-manifest verification and SHA-256 package integrity
  support built in (the first signed manifest ships with the next release).
- Secure owner administration with cryptographic authentication.

## System Requirements

- Windows 10 (64-bit, version 1903+) or Windows 11 (64-bit)
- x64 processor (Intel or AMD)
- 4 GB RAM
- 300 MB disk space

Windows ARM64 devices (Snapdragon, etc.) can run MarwanaOS through the
built-in Windows x64 emulation layer. There is no native ARM64 build
at this time.

## Getting Started

1. Download `MarwanaOS-1.0.0-beta.1-win-x64.zip`.
2. Extract the ZIP to any folder.
3. Run `MarwanaOS.exe`.
4. See [INSTALL.md](INSTALL.md) for detailed instructions.

## Known Issues and Limitations

- This is a **beta release**. You may encounter bugs or incomplete features.
- AI-powered features (Marwana AI, Marwana Chat) require a local
  [Ollama](https://ollama.com) installation and are entirely optional.
- MarwanaCraft is an experimental recreational feature included for testing.
- The first beta release manifest is not yet cryptographically signed
  (Ed25519 infrastructure is in place; signing begins with the next release).

## Reporting Bugs

Please report bugs via
[GitHub Issues](https://github.com/marwana20/MarwanaOS/issues).

Include:
- Your MarwanaOS version (Settings → System)
- Windows version and processor architecture
- Steps to reproduce the issue
- Error messages or screenshots if applicable

## What's Next

- Bug fixes based on beta feedback.
- Performance improvements.
- Additional mathematics tools.
- Ed25519-signed release manifests.
- Expanded documentation.

---

**Thank you for trying MarwanaOS!**
Your feedback helps shape the future of this tool for mathematics education.
