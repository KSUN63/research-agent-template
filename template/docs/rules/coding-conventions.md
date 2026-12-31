# Coding Conventions

These rules apply to every Python repository generated from this template, unless the user
explicitly instructs otherwise. The repository-specific rules are in its `CLAUDE.md`.

## Engineering

- Keep the code well documented, easy to maintain, and structured so that new features are easy to
  add. `change-scope.md` (Rule 3) states what one change contains and what is tested.
- Avoid reinventing the wheel. Before you add a feature, search the web for a well-developed and
  maintained package. If there is none, search the repository for functions that you can reuse.
  Refactor shared pieces into a higher-level abstraction.
- The project is at an early stage of fast development and is not in production. Large changes and
  refactoring for a better abstraction are welcome.
- Before you add a subpackage or move a boundary, update `ARCHITECTURE.md` and the import-linter
  contracts in the same commit.
- To explore a GitHub repository or another remote codebase, download it to the `.scratchpad/`
  folder and explore it there.

## Docstrings and documentation

- Docstrings are NumPy style with reST markup.
- Types live in annotations only; never repeat them in the docstring.
- Every public module, class and function has a docstring, because Sphinx autodoc builds the API
  reference from them.
- The description of a function or class is short and direct. Caveats go into a reST `.. note::`
  directive, and exceptions into a `Raises` section.
- The documentation is Sphinx + reStructuredText with the furo theme, autodoc and sphinx-click, built
  with warnings as errors. The template does not ship a Sphinx project. Until `docs/conf.py` exists
  and CI builds it, the documentation build is `not-verified`.
- Text for users and developers follows [the writing style](./writing-style.md).

## Checks

- The checks are ruff (lint and format), mypy (strict), import-linter and pytest.
- For a change in one package or subpackage, run the checks on that code only, and run the command
  that you changed.
- After a change of shared configuration or of a shared lower layer, also run the tests of the code
  that uses the change. Find that code by its imports and names.
- Do not run the whole test suite locally during the work unless the user asks for it. The full
  `tools/verify.py` runs the CI-safe subset once, before the step is closed, and CI runs it on
  every pull request.
- Run a test selection once per state of the code. Write its output to a file and read the file. Do
  not run the tests again only to read the result.
