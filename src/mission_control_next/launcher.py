"""Keep the installed desktop launcher's module name available."""

from mission_control_next.startup.launcher import (
    default_home as default_home,
    main as main,
    remote as remote,
    running as running,
    serve as serve,
    workspace_for as workspace_for,
)


if __name__ == "__main__":
    main()
