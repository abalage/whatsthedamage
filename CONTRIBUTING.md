# Contributing to whatsthedamage

Thank you for your interest in improving `whatsthedamage`! We welcome contributions of all kinds—bug fixes, features, documentation, and more.

## How to Contribute

1. **Fork the repository** and create your branch from `main`.
2. **Install dependencies** using the provided Makefile. Prerequisites: Python 3.11+, GNU make, and for the frontend Node.js 24+ with npm 10+.
   ```sh
   make dev
   ```
3. **Run tests** before and after making changes (`make lint` additionally runs the ruff and mypy strict quality gates):
   ```sh
   make test
   ```
4. **Follow project conventions:** Use the established structure described in [ARCHITECTURE.md](ARCHITECTURE.md).
5. **Document your changes** in code and update relevant docs such as [README.md](README.md).
6. **Open a pull request** with a clear description and motivation for your changes.

## Reviewing & Merging
- All PRs are reviewed for correctness, clarity, and adherence to project conventions.
- Address review comments promptly.
- Squash commits if requested before merging.

## Reporting Issues
- Use GitHub Issues for bugs, feature requests, and questions.
- Provide clear steps to reproduce, expected vs. actual behavior, and relevant logs/configs.

## Community & Support
- Be respectful and constructive in all communications.
- If you need help, open an issue or join discussions.