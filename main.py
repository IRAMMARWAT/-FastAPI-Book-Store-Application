import json
import os
from typing import Optional, List
from typing import Literal
import uuid
from uuid import uuid4

from fastapi import FastAPI, HTTPException, status
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
import random
from mangum import Mangum


# ======================
# DATA MODELS
# ======================

class BookInfo(BaseModel):
    """Book model with validation"""
    name: str = Field(..., min_length=1, max_length=200, description="Book title")
    genre: Literal["Fiction", "Non-Fiction", "Science", "Technology", "Biography", "Fantasy", "Mystery", "Romance", "History"] = Field(
        ..., description="Book genre"
    )
    price: float = Field(..., gt=0, le=1000, description="Book price (0-1000)")
    book_id: Optional[str] = Field(default_factory=lambda: str(uuid4()), description="Unique book identifier")
    
    class Config:
        json_schema_extra = {
            "example": {
                "name": "The Great Gatsby",
                "genre": "Fiction",
                "price": 12.99,
                "book_id": "123e4567-e89b-12d3-a456-426614174000"
            }
        }


class BookUpdate(BaseModel):
    """Model for updating book information"""
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    genre: Optional[Literal["Fiction", "Non-Fiction", "Science", "Technology", "Biography", "Fantasy", "Mystery", "Romance", "History"]] = None
    price: Optional[float] = Field(None, gt=0, le=1000)


# ======================
# FILE MANAGEMENT
# ======================

BOOKS_FILE = "books.json"

def load_books() -> List[dict]:
    """Load books from JSON file"""
    if not os.path.exists(BOOKS_FILE):
        # Create initial books if file doesn't exist
        initial_books = [
            {
                "name": "The Great Gatsby",
                "genre": "Fiction",
                "price": 12.99,
                "book_id": str(uuid4())
            },
            {
                "name": "A Brief History of Time",
                "genre": "Science",
                "price": 15.50,
                "book_id": str(uuid4())
            },
            {
                "name": "Becoming",
                "genre": "Biography",
                "price": 18.75,
                "book_id": str(uuid4())
            }
        ]
        save_books(initial_books)
        return initial_books
    
    try:
        with open(BOOKS_FILE, "r") as file:
            return json.load(file)
    except (json.JSONDecodeError, FileNotFoundError):
        return []


def save_books(books: List[dict]) -> None:
    """Save books to JSON file"""
    with open(BOOKS_FILE, "w") as file:
        json.dump(books, file, indent=2)


def find_book_by_id(book_id: str, books: List[dict]) -> Optional[dict]:
    """Find a book by its ID"""
    for book in books:
        if book.get("book_id") == book_id:
            return book
    return None


# ======================
# FASTAPI APPLICATION
# ======================

app = FastAPI(
    title="Book Store API",
    description="A REST API for managing a book store inventory",
    version="1.0.0",
    docs_url="/docs",  # Swagger UI
    redoc_url="/redoc"  # ReDoc
)

# Mangum handler for AWS Lambda (optional)
handler = Mangum(app)


# ======================
# API ENDPOINTS
# ======================

@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with API information"""
    return {
        "message": "Welcome to Book Store API",
        "version": "1.0.0",
        "endpoints": {
            "GET /books": "Get all books",
            "GET /books/{id}": "Get a specific book",
            "POST /books": "Add a new book",
            "PUT /books/{id}": "Update a book",
            "DELETE /books/{id}": "Delete a book",
            "GET /books/random": "Get a random book",
            "GET /books/genre/{genre}": "Get books by genre"
        }
    }


@app.get("/books", response_model=List[BookInfo], tags=["Books"])
async def get_all_books():
    """Get all books in the store"""
    books = load_books()
    return books


@app.get("/books/{book_id}", response_model=BookInfo, tags=["Books"])
async def get_book(book_id: str):
    """Get a specific book by ID"""
    books = load_books()
    book = find_book_by_id(book_id, books)
    
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book with ID {book_id} not found"
        )
    
    return book


@app.post("/books", response_model=BookInfo, status_code=status.HTTP_201_CREATED, tags=["Books"])
async def add_book(book: BookInfo):
    """Add a new book to the store"""
    books = load_books()
    
    # Check if book with same ID already exists
    if find_book_by_id(book.book_id, books):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Book with ID {book.book_id} already exists"
        )
    
    # Convert to dict and add to list
    book_dict = jsonable_encoder(book)
    books.append(book_dict)
    save_books(books)
    
    return book


@app.put("/books/{book_id}", response_model=BookInfo, tags=["Books"])
async def update_book(book_id: str, book_update: BookUpdate):
    """Update an existing book"""
    books = load_books()
    book_index = None
    
    # Find book index
    for i, book in enumerate(books):
        if book.get("book_id") == book_id:
            book_index = i
            break
    
    if book_index is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book with ID {book_id} not found"
        )
    
    # Update only provided fields
    updated_book = books[book_index].copy()
    update_data = book_update.dict(exclude_unset=True)
    
    for field, value in update_data.items():
        updated_book[field] = value
    
    # Validate the updated book
    try:
        BookInfo(**updated_book)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid update data: {str(e)}"
        )
    
    books[book_index] = updated_book
    save_books(books)
    
    return updated_book


@app.delete("/books/{book_id}", status_code=status.HTTP_200_OK, tags=["Books"])
async def delete_book(book_id: str):
    """Delete a book from the store"""
    books = load_books()
    
    # Filter out the book to delete
    original_length = len(books)
    books = [book for book in books if book.get("book_id") != book_id]
    
    if len(books) == original_length:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book with ID {book_id} not found"
        )
    
    save_books(books)
    
    return {
        "message": f"Book with ID {book_id} deleted successfully",
        "book_id": book_id
    }


@app.get("/books/random", response_model=BookInfo, tags=["Books"])
async def get_random_book():
    """Get a random book from the store"""
    books = load_books()
    
    if not books:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No books available in the store"
        )
    
    return random.choice(books)


@app.get("/books/genre/{genre}", response_model=List[BookInfo], tags=["Books"])
async def get_books_by_genre(genre: str):
    """Get books by genre"""
    books = load_books()
    
    # Validate genre
    valid_genres = ["Fiction", "Non-Fiction", "Science", "Technology", 
                    "Biography", "Fantasy", "Mystery", "Romance", "History"]
    
    if genre not in valid_genres:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid genre. Must be one of: {', '.join(valid_genres)}"
        )
    
    filtered_books = [book for book in books if book.get("genre") == genre]
    
    if not filtered_books:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No books found in genre: {genre}"
        )
    
    return filtered_books


@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "bookstore-api"}


# ======================
# APPLICATION STARTUP
# ======================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )