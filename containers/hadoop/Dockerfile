FROM docker.io/library/eclipse-temurin:11-jre-jammy

ARG HADOOP_VERSION=3.3.6

RUN apt-get update \
 && apt-get install -y --no-install-recommends bash ca-certificates curl procps \
 && rm -rf /var/lib/apt/lists/*

ENV HADOOP_HOME=/opt/hadoop
ENV HADOOP_CONF_DIR=/opt/hadoop/etc/hadoop
ENV JAVA_HOME=/opt/java/openjdk
ENV PATH=${HADOOP_HOME}/bin:${PATH}

RUN curl -fSL "https://archive.apache.org/dist/hadoop/common/hadoop-${HADOOP_VERSION}/hadoop-${HADOOP_VERSION}.tar.gz" -o /tmp/hadoop.tar.gz \
 && curl -fSL "https://archive.apache.org/dist/hadoop/common/hadoop-${HADOOP_VERSION}/hadoop-${HADOOP_VERSION}.tar.gz.sha512" -o /tmp/hadoop.tar.gz.sha512 \
 && echo "$(awk 'NR==1{print $NF}' /tmp/hadoop.tar.gz.sha512)  /tmp/hadoop.tar.gz" | sha512sum -c - \
 && tar -xzf /tmp/hadoop.tar.gz -C /opt \
 && mv "/opt/hadoop-${HADOOP_VERSION}" "${HADOOP_HOME}" \
 && rm -f /tmp/hadoop.tar.gz /tmp/hadoop.tar.gz.sha512 \
 && mkdir -p /hadoop/name /hadoop/data /hadoop/tmp

COPY conf/core-site.xml ${HADOOP_CONF_DIR}/core-site.xml
COPY conf/hdfs-site.xml ${HADOOP_CONF_DIR}/hdfs-site.xml
COPY conf/hadoop-env.sh ${HADOOP_CONF_DIR}/hadoop-env.sh
COPY entrypoint.sh /usr/local/bin/hdfs-entrypoint
RUN chmod +x /usr/local/bin/hdfs-entrypoint

EXPOSE 9000 9870 9864 9866 9867

ENTRYPOINT ["/usr/local/bin/hdfs-entrypoint"]
