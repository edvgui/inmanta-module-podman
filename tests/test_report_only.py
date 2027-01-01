"""
Copyright 2027 Guillaume Everarts de Velp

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

import json

import pytest
from pytest_inmanta.plugin import Project


def model(services: str) -> str:
    return f"""
        import mitogen
        import podman
        import podman::services
        import std

        host = std::Host(
            name="localhost",
            remote_agent=true,
            ip="127.0.0.1",
            os=std::linux,
            via=mitogen::Local(),
        )
        {services}
    """


def container(name: str, **options: object) -> str:
    return f"""
        podman::services::SystemdContainer(
            container=podman::Container(host=host, name="{name}", image="docker.io/library/alpine"),
            systemd_container_dir="/etc/containers/systemd",
            **{json.dumps(options)},
        )
    """


def pod(name: str, **options: object) -> str:
    return f"""
        podman::services::SystemdPod(
            pod=podman::Pod(host=host, name="{name}"),
            systemd_container_dir="/etc/containers/systemd",
            **{json.dumps(options)},
        )
    """


def auto_update(name: str, **options: object) -> str:
    return f"""
        podman::services::SystemdAutoUpdate(
            auto_update=podman::AutoUpdate(host=host),
            **{json.dumps(options)},
        )
    """


SERVICES = {
    "unit": (container, {"state": "running"}),
    "quadlet": (container, {"state": "running", "quadlet": True}),
    "removed": (container, {"state": "removed", "quadlet": True}),
    "timer": (container, {"state": "running", "on_calendar": "daily"}),
    "socket": (container, {"state": "running", "listen_stream": ["8080"]}),
    "pod": (pod, {"state": "running"}),
    "quadlet pod": (pod, {"state": "running", "quadlet": True}),
    "auto update": (auto_update, {"state": "running"}),
}


@pytest.mark.parametrize("report_only", [True, False])
@pytest.mark.parametrize("service", SERVICES)
def test_report_only(project: Project, service: str, report_only: bool) -> None:
    """
    All the files and units of a service follow its report_only attribute.
    """
    create, options = SERVICES[service]
    project.compile(
        model(create("a", **options, report_only=report_only)), no_dedent=False
    )

    resources = [
        r
        for r in project.resources.values()
        if r.id.entity_type != "files::SystemdDaemonReload"
    ]
    assert any(r.id.entity_type == "files::SystemdUnit" for r in resources)
    assert any("UnitFile" in r.id.entity_type for r in resources)
    assert {r.report_only for r in resources} == {report_only}


def test_shared_directories(project: Project) -> None:
    """
    A service in report only doesn't conflict with another one of the same host,
    whose directories it shares.
    """
    project.compile(
        model(
            container("a", state="running", quadlet=True, report_only=True)
            + container("b", state="running", quadlet=True)
        ),
        no_dedent=False,
    )

    assert project.get_resource(
        "files::SystemdUnit", name="container-a.service"
    ).report_only
    assert not project.get_resource(
        "files::SystemdUnit", name="container-b.service"
    ).report_only
    directory = project.get_resource("files::Directory", path="/etc/containers/systemd")
    assert not directory.report_only
