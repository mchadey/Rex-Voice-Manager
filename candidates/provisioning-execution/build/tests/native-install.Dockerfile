FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 php-cli sudo openssh-client && rm -rf /var/lib/apt/lists/*
WORKDIR /test
COPY scripts/rvm-native-install.py /test/install.py
COPY connector /test/native
COPY tests/native_install.py /test/test.py
RUN touch /run/rvm-native-install-test-marker
CMD ["python3", "/test/test.py"]
