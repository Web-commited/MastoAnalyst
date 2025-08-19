# Mastodon Sentiment Analysis Tool

Based on https://www.npmjs.com/package/sentiment

## Overview
This tool analyzes sentiment in Mastodon data stored in Elasticsearch. It processes posts from specified indices, performs sentiment analysis, and stores the results in a new index for further analysis and visualization.

## System Requirements
- Node.js v20.17.0 or higher
- npm v11.3.0 or higher
- Access to an Elasticsearch instance (v7.x or higher)
- Sufficient memory for processing large datasets (minimum 4GB recommended)

## Installation

### Setting up Node.js Environment

```bash
# Install Node.js version 20.17.0
nvm install 20.17.0

# Switch to Node.js version 20.17.0
nvm use 20.17.0

# Update npm to version 11.3.0
npm install -g npm@11.3.0
```

### Installing Dependencies
Navigate to the sentiment analysis tool directory and install required packages:

```bash
# Navigate to the sentiment tool directory
cd backend/functions/sentiment

# Install dependencies
npm install
```

This will install:
- `@elastic/elasticsearch`: Client library for Elasticsearch
- `sentiment`: JavaScript library for sentiment analysis

## Configuration
Before running the tool, need to configure the following parameters in the script:

### Elasticsearch Connection
Update the Elasticsearch connection settings

```javascript
const client = new Client({
  node: 'https://localhost:9200',  
  auth: {
    username: 'elastic',          
    password: 'elastic'            
  },
  ssl: {
    rejectUnauthorized: false     
  }
});
```

### Source and Target Indices
Specify which indices to process and where to store results:

```javascript
const sourceIndices = ['mastodon_aus_social', 'mastodon_mastodon_au'];  // Source indices
const targetIndex = 'mastodon_sentiment_analysis';  // Target index for results
```

### Batch Size
Adjust the batch size based on system resources:

```javascript
const BATCH_SIZE = 100;  // Increase or decrease to balance performance and memory usage
```

## Running the Tool
To start the sentiment analysis process:

```bash
npm start
```

The tool will:
1. Connect to Elasticsearch
2. Create a target index if it doesn't exist
3. Process documents from source indices in batches
4. Perform sentiment analysis on each document's content
5. Store results in the target index
6. Generate statistics about sentiment distribution


node analyze-mastodon-sentiment.js --index=mastodon_aus_social
node analyze-mastodon-sentiment.js --index=mastodon_mastodon_au