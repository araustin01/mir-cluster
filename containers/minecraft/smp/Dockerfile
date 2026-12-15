FROM openjdk:22-jdk-slim-bookworm

# install tmux
RUN apt-get update && \
    apt-get install -y procps && \
    apt-get install -y strace && \
    apt-get install -y tmux && \
    apt-get install -y reptyr && \
    apt-get clean

RUN mkdir -p /root

COPY .tmux.conf /root/.tmux.conf
COPY .bashrc /root/.bashrc
COPY entrypoint.sh /entrypoint.sh

RUN chmod +x /entrypoint.sh

RUN rm -f /minecraft/world/session.lock

WORKDIR /minecraft

ENTRYPOINT ["/bin/bash", "/entrypoint.sh"]

# Attach the pushed image to this repository (GitHub reads it at push time, and a package
# scoped to a user account is otherwise not linked to any repository). Last in the file on
# purpose: a LABEL earlier in the build would invalidate every cached layer above it.
LABEL org.opencontainers.image.source="https://github.com/araustin01/mir-cluster" \
      org.opencontainers.image.title="mir-cluster/minecraft-smp"
