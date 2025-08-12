from pymongo import MongoClient
import os
from dotenv import load_dotenv

# Load env
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))

MONGO_URI = os.getenv("MONGO_URI")
DB_NAME = os.getenv("DB_NAME")

client = MongoClient(MONGO_URI)
db = client[DB_NAME]
books_collection = db["books"]
db.books.delete_many({})

def seed_books():
    sample_books = [
        {
            "title": "The Great Gatsby",
            "author": "F. Scott Fitzgerald",
            "price": 399,
            "image": "https://upload.wikimedia.org/wikipedia/en/f/f7/TheGreatGatsby_1925jacket.jpeg"
        },
        {
            "title": "To Kill a Mockingbird",
            "author": "Harper Lee",
            "price": 299,
            "image": "https://m.media-amazon.com/images/I/81Ox45nFO-L.jpg"
        },
        {
            "title": "1984",
            "author": "George Orwell",
            "price": 249,
            "image": "https://m.media-amazon.com/images/I/71kxa1-0mfL.jpg"
        }
    ]

    if books_collection.count_documents({}) == 0:
        books_collection.insert_many(sample_books)
        print("✅ Sample books inserted!")
    else:
        print("ℹ️ Books already exist.")

if __name__ == "__main__":
    seed_books()
