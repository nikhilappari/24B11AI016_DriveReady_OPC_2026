"""Verify the Day 7 Python environment and local Groq configuration."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI  # Importing the SDK is part of the setup check.


if __name__ == "__main__":
    print("Python location:", sys.executable)
    print("Package imports worked!")
    load_dotenv(Path(__file__).with_name(".env"))
    print("Groq key loaded." if os.getenv("GROQ_API_KEY") else "Groq key is missing.")
