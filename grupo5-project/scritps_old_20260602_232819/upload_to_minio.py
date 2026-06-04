from minio import Minio

client = Minio(
    "localhost:9100",
    access_key="minioadmin",
    secret_key="minioadmin",
    secure=False
)

client.fput_object(
    bucket_name="reviews-raw",
    object_name="reviews.json",
    file_path="../data/reviews/reviews.json"
)

print("Archivo subido correctamente")