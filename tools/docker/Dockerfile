FROM python:3.12.16-slim-trixie AS debian

# Snapshot metadata stays available after the original Valid-Until timestamp.
RUN printf '%s\n' \
      'Types: deb' \
      'URIs: https://snapshot-cloudflare.debian.org/archive/debian/20261201T000000Z/' \
      'Suites: trixie trixie-updates' \
      'Components: main' \
      'Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg' \
      'Check-Valid-Until: no' '' \
      'Types: deb' \
      'URIs: https://snapshot-cloudflare.debian.org/archive/debian-security/20261201T000000Z/' \
      'Suites: trixie-security' \
      'Components: main' \
      'Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg' \
      'Check-Valid-Until: no' > /etc/apt/sources.list.d/debian.sources

FROM debian AS tools

ARG TARGETARCH
ARG GIT_VERSION=2.56.1
ARG GH_CLI_VERSION=2.106.0
ARG POWERSHELL_VERSION=7.4.22

RUN apt-get -o Acquire::Retries=3 update \
    && apt-get install --no-install-recommends --yes \
        build-essential curl libcurl4-openssl-dev libexpat1-dev libssl-dev xz-utils zlib1g-dev

WORKDIR /tmp/tool-sources

RUN curl --fail --location --silent --show-error --retry 3 \
      --output git.tar.xz "https://www.kernel.org/pub/software/scm/git/git-${GIT_VERSION}.tar.xz" \
    && tar -xf git.tar.xz \
    && make -C "git-${GIT_VERSION}" -j4 prefix=/usr/local DESTDIR=/output \
        NO_GETTEXT=1 NO_PERL=1 NO_PYTHON=1 NO_RUST=1 NO_TCLTK=1 all install

RUN set -eu; \
    case "$TARGETARCH" in \
      amd64) powershell_arch=x64 ;; \
      arm64) powershell_arch=arm64 ;; \
      *) echo "Unsupported checks image architecture: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    cli="gh_${GH_CLI_VERSION}_linux_${TARGETARCH}"; \
    cli_base="https://github.com/cli/cli/releases/download/v${GH_CLI_VERSION}"; \
    ps="powershell-${POWERSHELL_VERSION}-linux-${powershell_arch}.tar.gz"; \
    ps_base="https://github.com/PowerShell/PowerShell/releases/download/v${POWERSHELL_VERSION}"; \
    curl --fail --location --silent --show-error --retry 3 --remote-name-all \
      "$cli_base/$cli.tar.gz" "$cli_base/gh_${GH_CLI_VERSION}_checksums.txt" \
      "$ps_base/$ps" "$ps_base/hashes.sha256"; \
    awk -v file="$cli.tar.gz" '$2 == file { print; count++ } END { exit count != 1 }' \
      "gh_${GH_CLI_VERSION}_checksums.txt" > cli.sha256; \
    iconv -f UTF-16 -t UTF-8 hashes.sha256 > powershell-checksums.txt; \
    awk -v file="$ps" '{ sub(/\r$/, "", $2) } $2 == "*" file { print $1 "  " file; count++ } END { exit count != 1 }' \
      powershell-checksums.txt > powershell.sha256; \
    sha256sum --check cli.sha256 powershell.sha256; \
    tar -xf "$cli.tar.gz"; \
    install -m 755 "$cli/bin/gh" /output/usr/local/bin/gh; \
    mkdir -p /output/opt/powershell; \
    tar -xf "$ps" -C /output/opt/powershell; \
    ln -s /opt/powershell/pwsh /output/usr/local/bin/pwsh

FROM debian

ENV PYTHONDONTWRITEBYTECODE=1
ENV POWERSHELL_TELEMETRY_OPTOUT=1

WORKDIR /workspace

RUN apt-get -o Acquire::Retries=3 update \
    && apt-get install --no-install-recommends --yes libcurl4t64 libexpat1 libicu76 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=tools /output/ /
RUN git --version && gh --version && pwsh -NoLogo -NoProfile -Command '$PSVersionTable.PSVersion'

COPY tools/docker/requirements.lock /tmp/requirements.lock
RUN python -m pip install --no-cache-dir --no-deps -r /tmp/requirements.lock \
    && python -m pip check
