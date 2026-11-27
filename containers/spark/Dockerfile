FROM docker.io/library/python:3.11-slim-bookworm

ARG SPARK_VERSION=3.5.9
ARG ICEBERG_VERSION=1.10.2

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
 && apt-get install -y --no-install-recommends bash ca-certificates curl fonts-dejavu-core openjdk-17-jre-headless procps tini \
 && rm -rf /var/lib/apt/lists/*

ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
ENV SPARK_HOME=/opt/spark
ENV PATH=${SPARK_HOME}/bin:${PATH}
ENV PYSPARK_PYTHON=python3
ENV PYSPARK_DRIVER_PYTHON=python3

RUN curl -fsSL --retry 5 --retry-delay 5 --retry-all-errors --connect-timeout 30 "https://dlcdn.apache.org/spark/spark-${SPARK_VERSION}/spark-${SPARK_VERSION}-bin-hadoop3.tgz" -o /tmp/spark.tgz \
 && curl -fsSL --retry 5 --retry-delay 5 --retry-all-errors --connect-timeout 30 "https://dlcdn.apache.org/spark/spark-${SPARK_VERSION}/spark-${SPARK_VERSION}-bin-hadoop3.tgz.sha512" -o /tmp/spark.tgz.sha512 \
 && echo "$(awk 'NR==1{print $1}' /tmp/spark.tgz.sha512)  /tmp/spark.tgz" | sha512sum -c - \
 && tar -xzf /tmp/spark.tgz -C /opt \
 && ln -s "/opt/spark-${SPARK_VERSION}-bin-hadoop3" "${SPARK_HOME}" \
 && rm -f /tmp/spark.tgz /tmp/spark.tgz.sha512

RUN curl -fSL "https://repo.maven.apache.org/maven2/org/apache/iceberg/iceberg-spark-runtime-3.5_2.12/${ICEBERG_VERSION}/iceberg-spark-runtime-3.5_2.12-${ICEBERG_VERSION}.jar" -o "${SPARK_HOME}/jars/iceberg-spark-runtime-3.5_2.12-${ICEBERG_VERSION}.jar" \
 && curl -fSL "https://repo.maven.apache.org/maven2/org/apache/iceberg/iceberg-spark-runtime-3.5_2.12/${ICEBERG_VERSION}/iceberg-spark-runtime-3.5_2.12-${ICEBERG_VERSION}.jar.sha1" -o /tmp/iceberg.sha1 \
 && echo "$(cat /tmp/iceberg.sha1)  ${SPARK_HOME}/jars/iceberg-spark-runtime-3.5_2.12-${ICEBERG_VERSION}.jar" | sha1sum -c - \
 && rm -f /tmp/iceberg.sha1

RUN pip install --no-cache-dir \
    "numpy==2.1.3" \
    "pandas==2.2.3" \
    "matplotlib==3.9.2" \
    "pyarrow==17.0.0" \
    "pytest==8.3.3" \
    "statsmodels==0.14.4" \
    "plotly==5.24.1"

RUN python3 -c "import numpy, pandas, matplotlib, pyarrow, statsmodels, plotly; \
    print('numpy', numpy.__version__, 'statsmodels', statsmodels.__version__, 'plotly', plotly.__version__)"

COPY conf/spark-defaults.conf ${SPARK_HOME}/conf/spark-defaults.conf

WORKDIR /workspace

ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["sleep", "infinity"]
