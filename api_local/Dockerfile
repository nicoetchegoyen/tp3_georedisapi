FROM python:3.13-alpine

WORKDIR /api 
COPY requirements.txt .
RUN pip3 install -r requirements.txt

COPY . .

EXPOSE 5000
CMD ["python", "app.py"]