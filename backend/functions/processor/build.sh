#!/bin/sh

# pip3 install -r ${SRC_PKG}/requirements.txt -t ${SRC_PKG}

# mkdir -p ${SRC_PKG}/model_cache

# echo "Downloading BAAI/bge-m3 tokenizer..."
# python3 -c "
# from transformers import AutoTokenizer
# import os

# os.environ['TRANSFORMERS_CACHE'] = '${SRC_PKG}/model_cache'

# tokenizer = AutoTokenizer.from_pretrained('BAAI/bge-m3', use_fast=True)
# print('BAAI/bge-m3 tokenizer successfully downloaded and cached')
# "

# cp -r ${SRC_PKG} ${DEPLOY_PKG}

# echo "Build completed. BAAI/bge-m3 tokenizer is pre-downloaded in the deployment package."

pip3 install -r ${SRC_PKG}/requirements.txt -t ${SRC_PKG} && cp -r ${SRC_PKG} ${DEPLOY_PKG}
