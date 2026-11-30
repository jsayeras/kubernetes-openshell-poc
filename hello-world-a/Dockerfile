FROM node:22-bookworm-slim

ENV NODE_ENV=production
ENV HOME=/tmp
RUN npm install --global @opencode/cli \
    && useradd --create-home --uid 10001 agent
COPY entrypoint.sh /usr/local/bin/hello-world-a
RUN chmod 0555 /usr/local/bin/hello-world-a
USER 10001:10001
WORKDIR /tmp
ENTRYPOINT ["/usr/local/bin/hello-world-a"]
