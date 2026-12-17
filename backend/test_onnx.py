#!/usr/bin/env python3
# Test ONNX integration

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from models.ai_models import AIModels
from config.config import Config

def test_onnx_models():
    print("[🧪 Starting ONNX integration test]")
    
    # Load config
    config = Config()
    
    # Initialize AI models
    ai_models = AIModels(config)
    
    # Nomic ONNX model test
    if ai_models.onnx_session and ai_models.bert_tokenizer:
        print("[LOG]")
        
        try:
            # Test embedding generation with sample text
            test_texts = [LOG]
            result = ai_models._get_embeddings(test_texts)
            
            if result and 'embeddings' in result:
                print(f"[LOG] {len(result[LOG])} embeddings")
                print(f"[📊 Embedding dimension] {len(result[LOG][LOG])}")
            else:
                print("[LOG]")
                
        except Exception as e:
            print(f"[LOG] {e}")
    else:
        print("[LOG]")
    
    # EasyOCR ONNX model test
    if ai_models.easyocr_onnx_session:
        print("[LOG]")
    else:
        print("[LOG]")
    
    print("[🧪 ONNX integration test complete]")

if __name__ == "__main__":
    test_onnx_models()