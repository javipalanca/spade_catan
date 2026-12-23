# Installation

You need:

- Python 3.11, 3.12, 3.13 or 3.14, on Linux, macOS or Windows.
- `git`, because the rules engine is installed from its repository.

You do **not** need an XMPP server. SPADE agents talk through one, but `spade-catan` starts its own.

=== "uv (recommended)"

    ```bash
    git clone https://github.com/javipalanca/spade_catan
    cd spade_catan
    uv sync
    ```

    [uv](https://docs.astral.sh/uv/) takes seconds. It installs everything in the `.venv` folder of the project, so
    run the commands with `uv run`, as in `uv run spade-catan play`, or
    [activate](https://docs.astral.sh/uv/pip/environments/#using-a-virtual-environment) that environment.

=== "pip"

    ```bash
    git clone https://github.com/javipalanca/spade_catan
    cd spade_catan
    python -m venv .venv
    source .venv/bin/activate    # in Windows: .venv\Scripts\activate
    pip install -e .
    ```

    `pip` may take several minutes to resolve the dependencies.

Check that it works with a short game, told in the terminal:

```bash
spade-catan play --players heuristic,random --vps 4 --watch
```

The last lines tell who won. Yours will be another game:

```text
RED wins after 25 turns
winner: RED in 25 turns (BLUE 2, RED 4)
  decisions: 69
```

!!! note "It is not on PyPI"
    spade_catan uses parts of Catanatron that its last release on PyPI does not have, such as the trades between
    players, so it depends on a commit of its repository. PyPI does not accept packages that do that.

## Language models

The players that ask a [language model](../guides/language-models.md) need an extra:

=== "uv"

    ```bash
    uv sync --extra llm
    ```

=== "pip"

    ```bash
    pip install -e ".[llm]"
    ```

## Update

=== "uv"

    ```bash
    git pull
    uv sync
    ```

=== "pip"

    ```bash
    git pull
    pip install -e .
    ```

Next: [your first game](first-game.md).
