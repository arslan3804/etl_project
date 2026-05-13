FROM apache/airflow:2.9.3-python3.10

USER root

RUN apt-get update && apt-get install -y \
    curl \
    tar \
    openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/*

ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
ENV SPARK_VERSION=4.0.2
ENV HADOOP_VERSION=3
ENV SPARK_HOME=/opt/spark
ENV PATH="${SPARK_HOME}/bin:${PATH}"

RUN curl -fsSL "https://archive.apache.org/dist/spark/spark-${SPARK_VERSION}/spark-${SPARK_VERSION}-bin-hadoop${HADOOP_VERSION}.tgz" \
    | tar -xz -C /opt && \
    mv /opt/spark-${SPARK_VERSION}-bin-hadoop${HADOOP_VERSION} ${SPARK_HOME}

USER airflow

RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" \
    requests \
    python-dotenv \
    psycopg2-binary \
    kafka-python \
    cryptography \
    apache-airflow-providers-apache-spark