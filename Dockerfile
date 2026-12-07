# Bach4Popper: reproducible environment
#   docker build -t bach4popper .
#   docker run --rm -it bach4popper python3 run_experiment.py --dataset zendo1
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONHASHSEED=0

# SWI-Prolog 9 (used by Popper through pyswip) and Python 3
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 python3-venv swi-prolog-nox \
    && rm -rf /var/lib/apt/lists/*

RUN python3 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

WORKDIR /app

# Python dependencies (pinned) and the bundled Popper 1.1.0
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY external/popper ./external/popper
RUN pip install --no-cache-dir ./external/popper

COPY . .

# quick self-check at build time
RUN python3 -c "import clingo, pyswip, parsimonious, popper.loop; print('Bach4Popper environment OK')"

CMD ["/bin/bash"]
