const { Client } = require('@elastic/elasticsearch');
const Sentiment = require('sentiment');
const argv = require('yargs')
  .option('batch-size', {
    alias: 'b',
    description: 'Number of documents to process per batch',
    type: 'number',
    default: 200 //Max 200
  })
  .option('resume', {
    alias: 'r',
    description: 'Resume from the last interruption point',
    type: 'boolean',
    default: true
  })
  .option('index', {
    alias: 'i',
    description: 'Only process specified indices',
    type: 'array'
  })
  .help()
  .argv;

// Create sentiment analysis instance
const sentiment = new Sentiment();

// Create ES client
const client = new Client({
  node: 'https://localhost:9200',
  auth: {
    username: 'elastic',
    password: 'elastic'
  },
  ssl: {
    rejectUnauthorized: false  // Must be set to false to ignore self-signed certificates
  },
  maxRetries: 5,
  requestTimeout: 30000,    // Increased to 30 seconds
  sniffOnStart: false,      // Disable features that may cause problems
  sniffInterval: false
});


// Source and target indices
const sourceIndices = argv.index || ['mastodon_aus_social', 'mastodon_mastodon_au'];
const targetIndex = 'mastodon_sentiment_analysis';

// Batch size
const BATCH_SIZE = argv['batch-size'];

// Create target index
async function createTargetIndex() {
  try {
    const indexExists = await client.indices.exists({ index: targetIndex });
    
    if (indexExists.body) {
      console.log(`Index ${targetIndex} already exists. Skipping creation.`);
      return;
    }
    
    // Get mappings from source indices
    console.log('Getting mappings from source indices...');
    let combinedMappings = {
      properties: {
        id: { type: 'keyword' },
        original_index: { type: 'keyword' },
        sentiment_score: { type: 'float' },
        sentiment_comparative: { type: 'float' },
        sentiment_label: { type: 'keyword' },
        sentiment_positive: { type: 'keyword', index: false },
        sentiment_negative: { type: 'keyword', index: false }
      }
    };
    
    // Get mappings from all source indices
    for (const sourceIndex of sourceIndices) {
      try {
        console.log(`Getting mapping for index: ${sourceIndex}`);
        const mapping = await client.indices.getMapping({ index: sourceIndex });
        const indexMappings = mapping.body[sourceIndex].mappings.properties || {};
        
        // Merge source mappings with our combined mappings
        for (const [field, definition] of Object.entries(indexMappings)) {
          if (!combinedMappings.properties[field]) {
            combinedMappings.properties[field] = definition;
          }
        }
      } catch (error) {
        console.error(`Error getting mapping for index ${sourceIndex}:`, error);
        console.log('Continuing with available mappings...');
      }
    }
    
    console.log('Creating index with combined mappings...');
    await client.indices.create({
      index: targetIndex,
      body: {
        settings: {
          number_of_shards: 3,
          number_of_replicas: 1
        },
        mappings: combinedMappings
      }
    });
    
    console.log(`Created index ${targetIndex}`);
  } catch (error) {
    console.error(`Error creating index ${targetIndex}:`, error);
    throw error;
  }
}

// Analyze text sentiment
function analyzeSentiment(text, language) {
  if (!text) return { score: 0, comparative: 0, label: 'neutral', positive: [], negative: [] };
  
  // For non-English content, specific language processing logic can be added
  // For simplicity, we use the same analysis method for all languages
  const result = sentiment.analyze(text);
  
  return {
    score: result.score,
    comparative: result.comparative,
    label: result.score > 0 ? 'positive' : (result.score < 0 ? 'negative' : 'neutral'),
    positive: result.positive,
    negative: result.negative
  };
}

// Process data from a single index
async function processIndex(indexName, checkpoint = null) {
  console.log(`Processing index: ${indexName}`);
  let processedCount = checkpoint?.processedCount || 0;
  let scrollId = checkpoint?.scrollId || null;
  let searchAfter = checkpoint?.searchAfter || null;
  let totalProcessed = 0;
  
  try {
    console.log(`Checkpoint data: processedCount=${processedCount}, scrollId=${scrollId ? 'exists' : 'null'}, searchAfter=${JSON.stringify(searchAfter)}`);
    
    // If no scrollId, initialize query
    if (!scrollId) {
      console.log('No scrollId found, initializing new query...');
      const searchParams = {
        index: indexName,
        scroll: '24h', 
        size: BATCH_SIZE,
        body: {
          query: {
            match_all: {}
          }
        }
      };
      
      // If search_after parameter exists, add sort and search_after
      if (searchAfter) {
        console.log(`Using search_after with value: ${JSON.stringify(searchAfter)}`);
        searchParams.body.sort = [{ _id: "asc" }];
        searchParams.body.search_after = searchAfter;
      }
      
      console.log('Executing initial search query...');
      const response = await client.search(searchParams);
      console.log('Initial search query completed.');
      
      scrollId = response.body._scroll_id;
      let hits = response.body.hits.hits;
      let totalHits = response.body.hits.total.value;
      
      console.log(`Found ${totalHits} documents in ${indexName}, already processed: ${processedCount}`);
      console.log(`Retrieved ${hits.length} documents in this batch.`);
      
      // Save checkpoint
      console.log('Saving checkpoint...');
      saveCheckpoint({ 
        [indexName]: { 
          processedCount, 
          scrollId,
          searchAfter: hits.length > 0 ? [hits[hits.length - 1]._id] : null
        } 
      });
      console.log('Checkpoint saved.');
      
      // Process batch
      console.log('Processing batch...');
      await processBatch(hits, indexName, processedCount, totalHits);
      console.log('Batch processing completed.');
      processedCount += hits.length;
      totalProcessed += hits.length;
    }
    
    // Continue with scroll API
    let hasMore = true;
    while (hasMore && scrollId) {
      const scrollResponse = await client.scroll({
        scroll_id: scrollId,
        scroll: '30s' // Reduced from 2m to 30s
      });
      
      const hits = scrollResponse.body.hits.hits;
      hasMore = hits.length > 0;
      
      if (hasMore) {
        const totalHits = scrollResponse.body.hits.total.value;
        
        // Save checkpoint
        saveCheckpoint({ 
          [indexName]: { 
            processedCount, 
            scrollId,
            searchAfter: [hits[hits.length - 1]._id]
          } 
        });
        
        // Process batch
        await processBatch(hits, indexName, processedCount, totalHits);
        processedCount += hits.length;
        totalProcessed += hits.length;
      }
    }
    
    // Clear scroll when done
    if (scrollId) {
      await client.clearScroll({ scroll_id: scrollId });
    }
    
    console.log(`Completed processing ${indexName}: ${totalProcessed} documents processed`);
    return totalProcessed;
  } catch (error) {
    console.error(`Error processing index ${indexName}:`, error);
    // Save checkpoint
    saveCheckpoint({ 
      [indexName]: { 
        processedCount, 
        scrollId,
        searchAfter: searchAfter
      } 
    });
    throw error;
  }
}

// Function to save checkpoint
function saveCheckpoint(state) {
  try {
    const fs = require('fs');
    const path = require('path');
    const checkpointPath = path.join(__dirname, 'checkpoint.json');
    console.log(`Writing checkpoint to file: ${checkpointPath}`);
    fs.writeFileSync(checkpointPath, JSON.stringify(state, null, 2));
    console.log('Checkpoint file written successfully.');
  } catch (e) {
    console.error('Error saving checkpoint:', e);
  }
}

// Extract batch processing logic to a separate function
async function processBatch(hits, indexName, processedCount, totalHits) {
  console.log(`Building bulk operations for ${hits.length} documents...`);
  const bulkOperations = [];
  
  for (const doc of hits) {
    const source = doc._source;
    const content = source.content || '';
    const language = source.language || 'en';
    
    // Perform sentiment analysis
    const sentimentResult = analyzeSentiment(content, language);
    
    // Start with a copy of the original document
    const newDoc = { ...source };
    
    // Add sentiment analysis fields and metadata
    newDoc.id = doc._id;
    newDoc.original_index = indexName;
    newDoc.sentiment_score = sentimentResult.score;
    newDoc.sentiment_comparative = sentimentResult.comparative;
    newDoc.sentiment_label = sentimentResult.label;
    newDoc.sentiment_positive = sentimentResult.positive;
    newDoc.sentiment_negative = sentimentResult.negative;
    
    // Add to bulk operations
    bulkOperations.push(
      { index: { _index: targetIndex, _id: doc._id } },
      newDoc
    );
  }
  
  // Execute bulk operations
  if (bulkOperations.length > 0) {
    console.log(`Executing bulk operation with ${bulkOperations.length / 2} documents...`);
    const bulkResponse = await client.bulk({ 
      body: bulkOperations,
      timeout: '10s' // Reduced from 60s to 10s
    });
    console.log('Bulk operation completed.');
    
    if (bulkResponse.body.errors) {
      const failedItems = bulkResponse.body.items.filter(item => item.index.status >= 400);
      console.error(`Some items failed to index: ${failedItems.length} errors`);
    }
    
    console.log(`Processed ${processedCount + hits.length}/${totalHits} documents from ${indexName}`);
  }
}

// Main function
async function main() {
  try {
    console.log('Starting sentiment analysis process...');
    
    // Create target index
    await createTargetIndex();
    
    let totalProcessed = 0;
    
    // Read last processed position from file (if exists)
    let lastProcessedState = {};
    try {
      const fs = require('fs');
      const path = require('path');
      const checkpointPath = path.join(__dirname, 'checkpoint.json');
      if (fs.existsSync(checkpointPath)) {
        lastProcessedState = JSON.parse(fs.readFileSync(checkpointPath, 'utf8'));
        console.log(`Resuming from checkpoint: ${JSON.stringify(lastProcessedState)}`);
      }
    } catch (e) {
      console.error('Error reading checkpoint file:', e);
    }
    
    // Process each source index
    for (const indexName of sourceIndices) {
      // Check if index has already been processed
      if (lastProcessedState[indexName] && lastProcessedState[indexName].completed) {
        console.log(`Index ${indexName} was already completed. Skipping.`);
        totalProcessed += lastProcessedState[indexName].count || 0;
        continue;
      }
      
      const count = await processIndex(indexName, lastProcessedState[indexName]);
      totalProcessed += count;
      
      // Save processing state
      lastProcessedState[indexName] = { completed: true, count };
      saveCheckpoint(lastProcessedState);
    }
    
    console.log(`Process completed. Total documents processed: ${totalProcessed}`);
    
    // Get statistics for the new index
    const stats = await client.indices.stats({ index: targetIndex });
    console.log(`New index ${targetIndex} contains ${stats.body._all.primaries.docs.count} documents`);
    
    // Analyze sentiment distribution
    const sentimentDistribution = await client.search({
      index: targetIndex,
      body: {
        size: 0,
        aggs: {
          sentiment_labels: {
            terms: {
              field: 'sentiment_label',
              size: 10
            }
          },
          avg_sentiment: {
            avg: {
              field: 'sentiment_score'
            }
          },
          by_original_index: {
            terms: {
              field: 'original_index',
              size: 10
            },
            aggs: {
              sentiment_labels: {
                terms: {
                  field: 'sentiment_label',
                  size: 10
                }
              },
              avg_sentiment: {
                avg: {
                  field: 'sentiment_score'
                }
              }
            }
          }
        }
      }
    });
    
  } catch (error) {
    console.error('Error in main process:', error);
  }
}

// Run main function
main().catch(console.error); 