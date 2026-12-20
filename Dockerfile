# Build and test in one stage, ship only the binary in the next.
#
#   docker build -t calib-drift-monitor .
#   docker run --rm calib-drift-monitor demo
#   docker run --rm -v /path/to/kitti_raw:/data:ro -v "$PWD/out":/out calib-drift-monitor \
#       monitor --drive /data/2011_09_26/2011_09_26_drive_0005_sync --out /out/monitor.csv
FROM ubuntu:24.04 AS build
RUN apt-get update && apt-get install -y --no-install-recommends \
      g++ cmake ninja-build libeigen3-dev libgtest-dev ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY . .
RUN cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release \
    && cmake --build build \
    && ctest --test-dir build --output-on-failure

FROM ubuntu:24.04
RUN useradd --create-home cdm
COPY --from=build /src/build/cdm /usr/local/bin/cdm
USER cdm
ENTRYPOINT ["cdm"]
CMD ["demo"]
