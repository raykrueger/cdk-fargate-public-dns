# Contributing

Thanks for considering a contribution.

## Setup

- Use Node.js 24 or newer.
- Run `npx projen install` to install dependencies.
- Read `AGENTS.md` for the project layout, commands, and generated-file rules.

## Making changes

1. Create a branch from `main`.
2. Make your changes and add or update tests.
3. Change project configuration in `.projenrc.js`, not in generated files. Run `npx projen` to regenerate them.
4. Run `npx projen build` and make sure compilation, tests, lint, and packaging pass.
5. Review the diff and include any regenerated files with your changes.

## Commit messages

All commit messages must follow the [Git Conventional Commits specification](https://www.conventionalcommits.org/en/v1.0.0/). This is required.

Use this format:

```text
<type>: <short summary>
```

Examples:

```text
feat: add IPv6 support
fix: handle missing public IP addresses
chore: update dependencies
```

## Pull requests

- Keep each pull request focused on one change.
- Use a Conventional Commits title. CI accepts `feat`, `fix`, and `chore`.
- Describe the change and the verification you ran.
- Make sure the build and all checks pass before requesting review.
