FROM apify/actor-python:3.14

# Copy just requirements.txt first to leverage Docker layer caching
COPY --chown=myuser:myuser requirements.txt ./

RUN echo "Python version:" \
 && python --version \
 && echo "Pip version:" \
 && pip --version \
 && echo "Installing dependencies:" \
 && pip install -r requirements.txt \
 && echo "All installed Python packages:" \
 && pip freeze

# Copy the remaining files and directories with the source code
COPY --chown=myuser:myuser . ./

# Use compileall to ensure the runnability of the Actor Python code
RUN python3 -m compileall -q src/

# Launch the Actor via the src package (src/__main__.py installs reactor + runs main())
CMD ["python3", "-m", "src"]
