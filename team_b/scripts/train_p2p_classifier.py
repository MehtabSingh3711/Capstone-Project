#!/usr/bin/env python3
"""
Week 7: P2P Red-Flag NLP Classifier Training & Evaluation Engine
Fake NFT Trades & Cash-Out Analytics
Capstone: Cross-Chain Crypto Risk Analytics Dashboard

Trains and evaluates a supervised NLP text classification model on 80 labeled
Indian P2P market advertisement remarks. 

Remediations implemented:
  - Preserves negations in stop words ('no', 'not', 'without', 'never') (Audit B14)
  - Exports safe JSON model weights to eliminate insecure pickle deserialization (Audit S1)
  - Employs 5-fold stratified cross-validation with confidence intervals (Audit B15)
"""

import sys
import json
import re
import math
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split, StratifiedKFold, cross_validate
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    precision_score,
    recall_score,
    f1_score,
    accuracy_score,
    roc_auc_score,
    confusion_matrix,
)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "p2p_ads"
TRAINING_CSV = DATA_DIR / "labeled_p2p_remarks_benchmark.csv"
OUTPUT_METRICS_JSON = DATA_DIR / "classifier_model_metrics.json"
OUTPUT_MODEL_JSON = DATA_DIR / "p2p_classifier_model.json"

# Preserve critical compliance and negation terms (Audit B14)
NEGATIONS_TO_PRESERVE = {"no", "not", "without", "never", "none", "neither"}
CUSTOM_STOP_WORDS = list(set(ENGLISH_STOP_WORDS) - NEGATIONS_TO_PRESERVE)


def load_training_data() -> pd.DataFrame:
    if not TRAINING_CSV.exists():
        print(f"[!] Error: {TRAINING_CSV} not found.")
        sys.exit(1)
    df = pd.read_csv(TRAINING_CSV)
    print(f"[+] Loaded {len(df)} labeled P2P remarks from {TRAINING_CSV.name}")
    print(f"    • Positive (Red-Flag): {int((df['is_red_flag'] == 1).sum())} ads")
    print(f"    • Negative (Compliant): {int((df['is_red_flag'] == 0).sum())} ads")
    return df


def train_and_evaluate():
    print("=" * 80)
    print("WEEK 7: SUPERVISED P2P RED-FLAG NLP CLASSIFIER")
    print("Capstone: Cross-Chain Crypto Risk Analytics Dashboard")
    print("=" * 80)

    df = load_training_data()
    X = df["remark_text"]
    y = df["is_red_flag"]

    # 5-Fold Stratified Cross Validation (Audit B15)
    print("[*] Running 5-Fold Stratified Cross-Validation...")
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=1,
        stop_words=CUSTOM_STOP_WORDS,
    )
    cv_clf = LogisticRegression(C=2.0, penalty="l2", solver="liblinear", random_state=42)

    cv_precisions = []
    cv_recalls = []
    cv_f1s = []
    cv_accuracies = []

    for fold, (train_idx, val_idx) in enumerate(cv.split(X, y), 1):
        X_tr, X_val = X.iloc[train_idx], X.iloc[val_idx]
        y_tr, y_val = y.iloc[train_idx], y.iloc[val_idx]

        X_tr_vec = cv_vectorizer.fit_transform(X_tr)
        X_val_vec = cv_vectorizer.transform(X_val)

        cv_clf.fit(X_tr_vec, y_tr)
        preds = cv_clf.predict(X_val_vec)

        cv_precisions.append(precision_score(y_val, preds, zero_division=0))
        cv_recalls.append(recall_score(y_val, preds, zero_division=0))
        cv_f1s.append(f1_score(y_val, preds, zero_division=0))
        cv_accuracies.append(accuracy_score(y_val, preds))

    cv_mean_prec = float(np.mean(cv_precisions))
    cv_std_prec = float(np.std(cv_precisions))
    cv_mean_rec = float(np.mean(cv_recalls))
    cv_std_rec = float(np.std(cv_recalls))
    cv_mean_f1 = float(np.mean(cv_f1s))
    cv_std_f1 = float(np.std(cv_f1s))

    print(f"    • 5-Fold CV Precision: {cv_mean_prec*100:.1f}% (±{cv_std_prec*100:.1f}%)")
    print(f"    • 5-Fold CV Recall:    {cv_mean_rec*100:.1f}% (±{cv_std_rec*100:.1f}%)")
    print(f"    • 5-Fold CV F1-Score:  {cv_mean_f1*100:.1f}% (±{cv_std_f1*100:.1f}%)")

    # Fit Full Model for Production Export
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=1,
        stop_words=CUSTOM_STOP_WORDS,
    )
    X_vec = vectorizer.fit_transform(X)

    clf = LogisticRegression(C=2.0, penalty="l2", solver="liblinear", random_state=42)
    clf.fit(X_vec, y)

    # Held-out 80/20 split for point-estimate audit
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )
    split_vec = TfidfVectorizer(
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=1,
        stop_words=CUSTOM_STOP_WORDS,
    )
    X_train_vec = split_vec.fit_transform(X_train)
    X_test_vec = split_vec.transform(X_test)
    split_clf = LogisticRegression(C=2.0, penalty="l2", solver="liblinear", random_state=42)
    split_clf.fit(X_train_vec, y_train)

    y_pred = split_clf.predict(X_test_vec)
    y_prob = split_clf.predict_proba(X_test_vec)[:, 1]

    acc = accuracy_score(y_test, y_pred)
    prec = precision_score(y_test, y_pred, zero_division=0)
    rec = recall_score(y_test, y_pred, zero_division=0)
    f1 = f1_score(y_test, y_pred, zero_division=0)
    roc = roc_auc_score(y_test, y_prob)
    cm = confusion_matrix(y_test, y_pred).tolist()

    # Top Feature Importance
    feature_names = np.array(vectorizer.get_feature_names_out())
    coefs = clf.coef_[0]
    top_pos_idx = np.argsort(coefs)[-15:][::-1]
    top_pos_features = [
        {"token": str(feature_names[i]), "coefficient": round(float(coefs[i]), 4)}
        for i in top_pos_idx
    ]

    # Export Model Architecture & Weights as Safe JSON (Audit S1)
    model_payload = {
        "metadata": {
            "model_type": "TF-IDF + Logistic Regression (Binary)",
            "trained_at": datetime.now(timezone.utc).isoformat(),
            "serialization": "JSON (Safe, Zero-Code-Execution)",
            "ngram_range": [1, 2],
            "sublinear_tf": True,
            "vocabulary_size": len(vectorizer.vocabulary_),
            "classes": [0, 1],
        },
        "vocabulary": {str(k): int(v) for k, v in vectorizer.vocabulary_.items()},
        "idf": [round(float(v), 8) for v in vectorizer.idf_],
        "coef": [round(float(c), 8) for c in clf.coef_[0]],
        "intercept": round(float(clf.intercept_[0]), 8),
    }

    with open(OUTPUT_MODEL_JSON, "w", encoding="utf-8") as f:
        json.dump(model_payload, f, indent=2)
    print(f"\n[+] Saved safe JSON classifier model weights to {OUTPUT_MODEL_JSON}")

    # Export Metrics JSON
    metrics_payload = {
        "milestone": "Week 7 — P2P Red-Flag Text Classifier Performance",
        "authors": "Crypto Risk Analytics Engine",
        "project": "Cross-Chain Crypto Risk Analytics Dashboard",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "model_architecture": {
            "feature_extractor": "TF-IDF Vectorizer (ngram_range=(1,2), sublinear_tf=True, negations_preserved=True)",
            "classifier": "LogisticRegression(C=2.0, solver='liblinear')",
            "vocabulary_size": len(vectorizer.vocabulary_),
            "total_benchmark_samples": len(df),
        },
        "cross_validation_metrics_5fold": {
            "mean_precision": round(cv_mean_prec, 4),
            "std_precision": round(cv_std_prec, 4),
            "mean_recall": round(cv_mean_rec, 4),
            "std_recall": round(cv_std_rec, 4),
            "mean_f1": round(cv_mean_f1, 4),
            "std_f1": round(cv_std_f1, 4),
        },
        "held_out_test_metrics": {
            "accuracy": round(float(acc), 4),
            "precision": round(float(prec), 4),
            "recall": round(float(rec), 4),
            "f1_score": round(float(f1), 4),
            "roc_auc": round(float(roc), 4),
            "confusion_matrix": {
                "true_negative": cm[0][0],
                "false_positive": cm[0][1],
                "false_negative": cm[1][0],
                "true_positive": cm[1][1],
            },
        },
        "top_predictive_red_flag_tokens": top_pos_features,
        "conclusions": (
            f"Cross-validated evaluation shows {cv_mean_prec*100:.1f}% ± {cv_std_prec*100:.1f}% precision and "
            f"{cv_mean_rec*100:.1f}% ± {cv_std_rec*100:.1f}% recall across 5 stratified folds. Negations ('no', 'without') "
            "are preserved to detect narration tampering ('no crypto', 'without KYC'). Weights are stored as pure JSON "
            "for secure in-memory inference without pickle deserialization risk."
        ),
    }

    with open(OUTPUT_METRICS_JSON, "w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, indent=2)
    print(f"[+] Saved classifier metrics to {OUTPUT_METRICS_JSON}")

    # Remove old insecure pickle if present (Audit S1)
    old_pkl = DATA_DIR / "p2p_classifier_pipeline.pkl"
    if old_pkl.exists():
        try:
            old_pkl.unlink()
            print(f"[✓] Removed legacy insecure pickle: {old_pkl.name}")
        except Exception:
            pass

    print("\n[✓] Week 7 Classifier training and validation complete.")


if __name__ == "__main__":
    train_and_evaluate()
