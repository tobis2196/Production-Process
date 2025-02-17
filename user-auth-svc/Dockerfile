# Use Python 3.12 as the base image
FROM python:3.12
# Set working directory inside the container
WORKDIR /root
# Upgrade pip
RUN pip install --upgrade pip
# Copy the requirements file and install dependencies
COPY requirements.txt requirements.txt
RUN pip install -r requirements.txt
# Copy the entire application
COPY . .
# Start the service
CMD ["python", "user-auth.py"]
