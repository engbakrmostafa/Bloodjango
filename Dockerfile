FROM python:3.12-slim-bookworm AS builder
WORKDIR /build
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl clang-16 libc6-dev && rm -rf /var/lib/apt/lists/* && ln -s /usr/bin/clang-16 /usr/local/bin/clang
RUN mkdir /opt/blood && cd /opt/blood && curl -fsSL --retry 3 https://github.com/anomalyco/blood/releases/download/v0.0.26/blood-0.0.26-linux-x86_64.tar.gz -o tools.tgz && echo '48d8559540831112ae35d5699db990eec5176566eee8e3ac29505fd34e62c1e6  tools.tgz' | sha256sum -c - && tar xzf tools.tgz
ENV PATH="/opt/blood:${PATH}"
COPY core ./core
RUN cd core && blood check && blood test && blood build --release -o /build/bj-core && chmod 755 /build/bj-core

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 BJ_CONTAINER=1
WORKDIR /app
RUN groupadd --gid 16601 bj && useradd --uid 16601 --gid 16601 --no-create-home bj && mkdir -m 700 .state && chown bj:bj .state
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=builder /build/bj-core .
COPY manage.py .
COPY bloodjango ./bloodjango
COPY inventory ./inventory
USER 16601:16601
CMD ["python","manage.py","runserver"]
