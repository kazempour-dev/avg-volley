# AVG Volley

Website and management panel of Afghan Volleyball Genève, in French, English,
German and Persian. [راهنمای فارسی](README_FA.md)

**Live:** <https://avgvolley.ch> · Results and the league table update themselves from the
Swiss Volley API. Built by [Hossein Kazempour](https://kazempour.dev).

```sh
make setup      # virtual environment, packages, database
make demo       # optional: fictional sample data and panel roles
venv/bin/python manage.py create_local_manager --username me --role "Club manager"
make run
```

- Site: <http://public.localhost:8012/>
- Panel: <http://panel.localhost:8012/>

| Command | Purpose |
|---|---|
| `make -j6 test` | Unit and regression tests |
| `make e2e` | Real browser, temporary database |
| `make lint` | Ruff and missing migrations |

Windows without `make`: create a virtual environment, install
`requirements-dev.txt`, then use the commands listed in the `Makefile`.

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) before changing code.
Configuration is described in [.env.example](.env.example), server files and
recovery in [deployment/](deployment/ROLLBACK_FA.md).
