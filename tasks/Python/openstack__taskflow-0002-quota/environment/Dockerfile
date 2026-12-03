# Harbor environment: self-contained build of openstack/taskflow at the task's base commit.
# License: openstack/taskflow is Apache-2.0 (a permissive license).
FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e
RUN apt-get update && apt-get install -y --no-install-recommends git curl ca-certificates procps nodejs npm build-essential && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -U "pip==26.2.1" setuptools wheel
ENV PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1
ARG REPO=openstack/taskflow
ARG BASE_COMMIT=571351cd04545ec10001ad268e7c3097244c549c
WORKDIR /app
RUN git init -q /app && git -C /app remote add origin https://github.com/${REPO}.git && git -C /app fetch -q --depth 1 origin ${BASE_COMMIT} && git -C /app checkout -q FETCH_HEAD && test "$(git -C /app rev-parse HEAD)" = "${BASE_COMMIT}"
# taskflow is installed editable from the pinned checkout (never from PyPI) with the same extras and
# test requirements as the image the task was measured on, every distribution pinned to the version
# in that image (its `pip freeze --exclude-editable`).
RUN printf '%s\n' 'alembic==1.20.0' 'amqp==5.4.1' 'attrs==26.1.0' 'automaton==3.5.0' 'autopage==0.6.0' 'cachetools==7.2.1' 'certifi==2026.7.22' 'cffi==2.1.1' 'charset-normalizer==3.5.2' 'click==8.5.0' 'cliff==4.16.0' 'cmd2==4.3.0' 'daiquiri==3.4.0' 'debtcollector==3.1.0' 'dnspython==2.9.0' 'etcd3gw==2.7.0' 'eventlet==0.41.2' 'fasteners==0.20' 'fixtures==4.3.2' 'futurist==3.5.0' 'greenlet==3.5.6' 'idna==3.20' 'iniconfig==2.3.1' 'iso8601==2.1.0' 'Jinja2==3.1.6' 'jsonschema==4.26.0' 'jsonschema-specifications==2025.9.1' 'kazoo==2.11.0' 'kombu==5.6.2' 'Mako==1.4.3' 'markdown-it-py==4.2.0' 'MarkupSafe==3.0.4' 'mdurl==0.1.2' 'msgpack==1.2.3' 'netaddr==1.3.0' 'networkx==3.7' 'oslo.i18n==6.9.0' 'oslo.serialization==5.11.0' 'oslo.utils==10.2.0' 'oslotest==6.1.1' 'packaging==26.3' 'pbr==7.1.3' 'pifpaf==3.4.0' 'pluggy==1.6.0' 'prettytable==3.18.0' 'prompt_toolkit==3.0.53' 'psutil==7.2.2' 'psycopg==3.3.6' 'pycparser==3.11' 'pydot==4.0.1' 'pydotplus==2.0.2' 'Pygments==2.21.0' 'PyMySQL==1.2.3' 'pyparsing==3.3.3' 'pyperclip==1.11.0' 'pytest==9.1.1' 'python-json-logger==4.2.0' 'python-subunit==1.4.6' 'PyYAML==6.0.3' 'redis==8.1.0' 'referencing==0.37.0' 'requests==2.34.2' 'rich==15.0.0' 'rich-argparse==1.8.0' 'rpds-py==2026.9.1' 'setuptools==84.0.0' 'SQLAlchemy==2.1.4' 'stestr==4.2.1' 'stevedore==5.9.1' 'tenacity==9.2.1' 'testscenarios==0.7.0' 'testtools==2.9.1' 'tomlkit==0.15.1' 'typing_extensions==4.16.0' 'tzdata==2026.5' 'urllib3==2.8.0' 'vine==5.1.0' 'voluptuous==0.16.0' 'wcwidth==0.9.2' 'wheel==0.48.0' 'wrapt==2.5.1' 'xattr==1.3.0' > /tmp/constraints.txt
RUN cd /app && PBR_VERSION=6.1.0 pip install -e '.[zookeeper,redis,etcd,workers,eventlet,database]' -r test-requirements.txt pytest -c /tmp/constraints.txt && test -z "$(git -C /app status --porcelain)" && python -c "import taskflow, os; assert os.path.dirname(taskflow.__file__) == '/app/taskflow'"
CMD ["/bin/bash"]
