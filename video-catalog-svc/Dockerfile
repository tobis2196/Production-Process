# Use Python as base image
FROM python:3.12.0

# Set working directory inside the container
WORKDIR /app

# Copy all application files into the container
COPY . /app

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Expose the port
EXPOSE 5000

# Run the application
CMD ["python", "video-catalog.py"]
