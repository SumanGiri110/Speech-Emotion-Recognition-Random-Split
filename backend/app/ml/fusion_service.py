from typing import Dict, Optional
import logging

logger = logging.getLogger(__name__)

def fuse(video: Optional[Dict[str, float]], audio: Optional[Dict[str, float]], strategy: str = "weighted_average") -> Dict[str, float]:
    """Fuse video and audio emotion predictions using specified strategy.
    
    Args:
        video: Video emotion predictions
        audio: Audio emotion predictions  
        strategy: Fusion strategy ('weighted_average', 'max', 'adaptive')
        
    Returns:
        Fused emotion predictions
    """
    try:
        if not video and not audio:
            logger.warning("Both video and audio predictions are None")
            return {}
            
        if not video:
            logger.info("Video prediction is None, using audio only")
            return audio or {}
            
        if not audio:
            logger.info("Audio prediction is None, using video only")
            return video or {}
            
        # Get union of all emotion labels
        labels = set(video.keys()) | set(audio.keys())
        result: Dict[str, float] = {}
        
        if strategy == "weighted_average":
            # Give more weight to video (0.6) than audio (0.4)
            for k in labels:
                v = video.get(k, 0.0)
                a = audio.get(k, 0.0)
                result[k] = 0.6 * v + 0.4 * a
                
        elif strategy == "max":
            # Take maximum confidence for each emotion
            for k in labels:
                v = video.get(k, 0.0)
                a = audio.get(k, 0.0)
                result[k] = max(v, a)
                
        elif strategy == "adaptive":
            # Adaptive weighting based on confidence levels
            video_confidence = max(video.values()) if video else 0.0
            audio_confidence = max(audio.values()) if audio else 0.0
            total_confidence = video_confidence + audio_confidence
            
            if total_confidence > 0:
                video_weight = video_confidence / total_confidence
                audio_weight = audio_confidence / total_confidence
            else:
                video_weight = audio_weight = 0.5
                
            for k in labels:
                v = video.get(k, 0.0)
                a = audio.get(k, 0.0)
                result[k] = video_weight * v + audio_weight * a
                
        else:
            logger.warning(f"Unknown fusion strategy: {strategy}, using weighted_average")
            return fuse(video, audio, "weighted_average")
        
        # Normalize results to ensure they sum to 1
        total = sum(result.values())
        if total > 0:
            result = {k: v / total for k, v in result.items()}
        
        return result
        
    except Exception as e:
        logger.error(f"Error in emotion fusion: {e}")
        # Return video predictions as fallback
        return video or audio or {}

