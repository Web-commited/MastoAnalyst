# Frontend - Jupyter Notebook

## Overview
This directory contains the Jupyter Notebook frontend interface for data analysis and visualization.

## Prerequisites
- Python 3.8+
- pip (Python package manager)

## Setup

1. Install Dependencies
```bash
pip install -r requirements.txt
```

2. Start Jupyter Server
```bash
jupyter notebook
```
The server will start and automatically open in your default browser. If not, copy the URL shown in the terminal.

## Project Structure
```
frontend/
├── scenarios.ipynb              
└── requirements.txt        
```

## Usage
1. Navigate to the project directory
```bash
cd frontend
```

2. Start the Jupyter server
```bash
jupyter notebook
```

3. Start port-forwarding for fission

```bash
make relay-fission
```

4. Access the notebooks through your web browser at:
```
http://localhost:8888
```

