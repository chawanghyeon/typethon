FROM rust:1.97.1-slim
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y clang python3 python3-click python3-typer python3-numpy && rm -rf /var/lib/apt/lists/*
WORKDIR /work
ENV CARGO_TARGET_DIR=/work/target CARGO_BUILD_JOBS=4
CMD ["sh", "-c", "cargo run --quiet --package xtask -- tests"]
