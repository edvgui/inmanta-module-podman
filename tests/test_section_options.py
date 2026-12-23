"""
Copyright 2026 Guillaume Everarts de Velp

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

Contact: edvgui@gmail.com
"""

import pytest
from pytest_inmanta.plugin import Project

from inmanta.ast import CompilerException


def compile_service(project: Project, options: str) -> None:
    project.compile(
        f"""
import podman
import podman::services
import mitogen
import std

host = std::Host(
    name="localhost",
    remote_agent=true,
    ip="127.0.0.1",
    os=std::linux,
    via=mitogen::Local(),
)
podman::services::SystemdContainer(
    container=podman::Container(host=host, name="app", image="alpine"),
    state="stopped",
    systemd_unit_dir="/tmp/systemd/user",
    systemctl_command=["systemctl", "--user"],
    {options}
)
""",
        no_dedent=False,
    )


def unit_lines(project: Project, suffix: str) -> list[str]:
    """
    Return the lines of the only generated unit file with the given suffix.
    """
    [content] = [
        r.content
        for r in project.resources.values()
        if getattr(r, "path", "").endswith(suffix)
    ]
    return content.splitlines()


def test_timer_options(project: Project) -> None:
    compile_service(project, 'on_calendar="daily",')
    assert not [
        line for line in unit_lines(project, ".timer") if line.startswith("Persistent")
    ]

    compile_service(
        project,
        'on_calendar="daily",'
        'timer_options={"persistent": true, "extra": {"WakeSystem": true}},',
    )
    lines = unit_lines(project, ".timer")
    assert "OnCalendar=daily" in lines
    assert "Persistent=true" in lines
    assert "WakeSystem=true" in lines


def test_socket_options(project: Project) -> None:
    compile_service(
        project,
        'listen_stream=["8080"], socket_options={"socket_mode": "0660"},',
    )
    lines = unit_lines(project, ".socket")
    assert "ListenStream=8080" in lines
    assert "SocketMode=0660" in lines


@pytest.mark.parametrize(
    "options, error",
    [
        ('timer_options={"unit": "other.service"},', "unit is set twice"),
        ('timer_options={"persistant": true},', "no attribute persistant"),
        ('socket_options={"service": "other.service"},', "service is set twice"),
    ],
)
def test_invalid_options(project: Project, options: str, error: str) -> None:
    """
    An option that the module already sets, or that doesn't exist, is rejected.
    """
    with pytest.raises(CompilerException) as exc_info:
        compile_service(
            project, 'on_calendar="daily", listen_stream=["8080"],' + options
        )
    # The cause is only part of the full trace
    assert error in exc_info.value.format_trace()
