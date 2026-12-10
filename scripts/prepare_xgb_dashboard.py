"""Produce a fresh XGBoost explanation using the frozen training environment."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.special import expit
import xgboost as xgb

MODEL_SHA = '301e7b873bedf8e4f932f72a04d2c2f40bfbdb9ae5347b8dfc7d1d26297bc5fd'
TEST_SHA = 'eb4bb0db9b50ad664698ee44326992b528b498099b236ad708db92dcad69a52d'


def prepare(bundle, position):
    manifest = json.loads((bundle / 'manifest.json').read_text(encoding='utf-8'))
    model_path, test_path = bundle / 'models/XGB.joblib', bundle / 'data/test.csv'
    for path, expected in ((model_path, MODEL_SHA), (test_path, TEST_SHA)):
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Checksum mismatch: {path.name}')
    if (xgb.__version__ != '2.1.4' or manifest['selected_model'] != 'XGB'
            or manifest['label_mapping'] != {'0': 'Good', '1': 'Bad'}):
        raise ValueError('Unexpected environment, model or class mapping')
    model = joblib.load(model_path)
    if list(model.classes_) != [0, 1]:
        raise ValueError('Unexpected class order')
    data = pd.read_csv(test_path)
    row = data[data.source_position == position]
    if len(row) != 1:
        raise ValueError('Test position not found')
    features = manifest['feature_order']
    if len(features) != 43 or len(set(features)) != 43:
        raise ValueError('Unexpected feature order')
    X = row[features]
    matrix = xgb.DMatrix(X)
    booster = model.get_booster()
    values = booster.predict(matrix, pred_contribs=True, approx_contribs=False)[0]
    margin = float(booster.predict(matrix, output_margin=True)[0])
    probability = float(model.predict_proba(X)[0, 1])
    if abs(float(values.sum()) - margin) > 1e-5 or abs(float(expit(margin)) - probability) > 1e-5:
        raise ValueError('TreeSHAP consistency check failed')
    return {'dataset_id': 'fico_heloc_iclr2025', 'threshold': float(manifest['selected_threshold']),
            'prediction': {'risk_probability': probability, 'model_version': 'heloc-standard-v1-xgb-2338',
                           'model_artifact_sha256': MODEL_SHA},
            'explanation': {'method': 'xgboost_native_treeshap_tree_path_dependent', 'output_space': 'raw',
                            'base_value': float(values[-1]), 'model_output': margin,
                            'feature_contributions': [{'feature': name, 'value': float(value)}
                                                      for name, value in zip(features, values[:-1], strict=True)]}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--position', type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.bundle, args.position), allow_nan=False))
