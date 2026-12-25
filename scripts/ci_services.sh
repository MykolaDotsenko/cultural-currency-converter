#!/bin/sh
# Start the PostgreSQL and Redis that the CI jobs test against.
#
# The three registries carry the same official images. Each one limits free downloads, so when one
# refuses, the next is asked. Both images get a local name that later steps use again.
set -eu

fetch() {
  image=$1
  local_name=$2
  for pause in 5 20 0; do
    for registry in public.ecr.aws/docker/library mirror.gcr.io/library docker.io/library; do
      if timeout 120 docker pull --quiet "$registry/$image"; then
        docker tag "$registry/$image" "$local_name"
        return 0
      fi
      echo "$registry did not give $image, asking the next one." >&2
    done
    sleep "$pause"
  done
  echo "No registry gave $image." >&2
  return 1
}

wait_for() {
  name=$1
  shift
  tries=0
  until docker exec "$name" "$@" >/dev/null 2>&1; do
    tries=$((tries + 1))
    if [ "$tries" -ge 60 ]; then
      echo "$name did not start." >&2
      docker logs "$name" >&2
      return 1
    fi
    sleep 1
  done
}

fetch postgres:18.6-alpine ci-postgres:18.6
fetch redis:8.2.2-alpine ci-redis:8.2.2

docker run --detach --name ci-postgres --publish 5432:5432 \
  --env POSTGRES_DB=cultural_currency_test \
  --env POSTGRES_USER=postgres \
  --env POSTGRES_PASSWORD=postgres \
  ci-postgres:18.6
docker run --detach --name ci-redis --publish 6379:6379 ci-redis:8.2.2

# During its first start PostgreSQL answers on the socket only, so ask over the network address.
wait_for ci-postgres pg_isready --host=127.0.0.1 --username=postgres --dbname=cultural_currency_test
wait_for ci-redis redis-cli ping
