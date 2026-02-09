# -*- coding: utf-8 -*-
"""
가격 예측 모델 학습 v2 (4-Model Ensemble 개선판)
실행: python -u train_model_v2.py

개선 사항:
- 피처 강화: 코어 개수, CPU 시리즈, CPU 코드명, 메인보드 칩셋, SSD 형태 추가
- 구간별 가중 손실: 각 모델이 다른 가격대에 집중
- 소수 구간 오버샘플링: 300만+ 데이터 복제

모델 구성:
- base: 저가(50~100만) 2배 가중, 직접 가격, MSE
- v1  : 중저가(100~200만) 가중, 로그 가격, MSE
- v2  : 중고가(150~300만) 가중, 로그 가격, Huber
- v3  : 고가(300만+) 3배 가중, 직접 가격, Huber, 추출 제조사
"""

import os
import sys

# 프로젝트 루트를 import 경로에 추가
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)
os.chdir(_PROJECT_ROOT)

import json
import pickle
import re
import time
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader, WeightedRandomSampler
from torchvision import transforms
from PIL import Image
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.model_selection import train_test_split
from scipy.optimize import minimize
from core.price_ai_model import MultiModalPriceModel

# ============================================================
# 설정
# ============================================================
DEVICE = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
IMAGE_DIR = 'data/images/images_category_112756'
BATCH_SIZE = 16
SEED = 42
OUTPUT_PREFIX = 'models/price_model_efn2'

torch.manual_seed(SEED)
np.random.seed(SEED)

# 가격 구간 정의
PRICE_RANGES = {
    '50~100만':  (500000, 1000000),
    '100~150만': (1000000, 1500000),
    '150~200만': (1500000, 2000000),
    '200~300만': (2000000, 3000000),
    '300만+':    (3000000, 10000000),
}

# 4개 모델 학습 설정 (구간별 가중)
MODEL_CONFIGS = [
    {
        'name': 'base',
        'price_transform': 'direct',
        'loss': 'mse',
        'lr': 3e-4,
        'epochs': 80,
        'freeze_epochs': 10,
        'use_extracted_mfr': False,
        'augment': 'normal',
        # 저가 구간 가중
        'range_weights': {
            '50~100만': 2.5, '100~150만': 1.0, '150~200만': 0.8,
            '200~300만': 0.8, '300만+': 1.5,
        },
    },
    {
        'name': 'v1',
        'price_transform': 'log',
        'loss': 'mse',
        'lr': 1e-4,
        'epochs': 80,
        'freeze_epochs': 10,
        'use_extracted_mfr': False,
        'augment': 'normal',
        # 중저가 구간 가중
        'range_weights': {
            '50~100만': 1.2, '100~150만': 2.0, '150~200만': 2.0,
            '200~300만': 1.0, '300만+': 1.0,
        },
    },
    {
        'name': 'v2',
        'price_transform': 'log',
        'loss': 'huber',
        'lr': 2e-4,
        'epochs': 80,
        'freeze_epochs': 5,
        'use_extracted_mfr': False,
        'augment': 'strong',
        # 중고가 구간 가중
        'range_weights': {
            '50~100만': 0.8, '100~150만': 1.2, '150~200만': 2.0,
            '200~300만': 2.0, '300만+': 1.5,
        },
    },
    {
        'name': 'v3',
        'price_transform': 'direct',
        'loss': 'huber',
        'lr': 1.5e-4,
        'epochs': 80,
        'freeze_epochs': 10,
        'use_extracted_mfr': True,
        'augment': 'normal',
        # 고가 구간 가중
        'range_weights': {
            '50~100만': 1.5, '100~150만': 0.8, '150~200만': 1.0,
            '200~300만': 1.5, '300만+': 3.0,
        },
    },
]


# ============================================================
# 로깅
# ============================================================
def log(msg=''):
    print(msg, flush=True)


def log_separator(char='=', length=70):
    log(char * length)


def format_time(seconds):
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}h {m}m {s}s"
    elif m > 0:
        return f"{m}m {s}s"
    return f"{s}s"


def get_price_range_name(price):
    for rng_name, (lo, hi) in PRICE_RANGES.items():
        if lo <= price < hi:
            return rng_name
    return '300만+'


# ============================================================
# 데이터 로딩
# ============================================================
def load_passmark_maps():
    cpu_map, gpu_map = {}, {}
    cpu_df = pd.read_csv('data/csv/passmark_cpu_id.csv')
    for _, row in cpu_df.iterrows():
        cid = str(row['cpu_id']).strip()
        score = row['score']
        if cid and not pd.isna(score):
            cpu_map[cid] = float(score)

    gpu_df = pd.read_csv('data/csv/passmark_gpu_id.csv')
    for _, row in gpu_df.iterrows():
        gid = str(row['gpu_id']).strip()
        score = row['score']
        if gid and not pd.isna(score):
            gpu_map[gid] = float(score)

    log(f"  Passmark CPU: {len(cpu_map)}개, GPU: {len(gpu_map)}개")
    return cpu_map, gpu_map


def load_data():
    log("데이터 로딩 중...")

    products_csv = pd.read_csv('data/csv/products_total_id.csv', encoding='cp949')
    log(f"  CSV 제품: {len(products_csv)}개")

    with open('data/db_export/danawa_new_db_products.json', 'r', encoding='utf-8') as f:
        products_json = pd.DataFrame(json.load(f))
    with open('data/db_export/danawa_new_db_price_history.json', 'r', encoding='utf-8') as f:
        prices_json = pd.DataFrame(json.load(f))
    with open('data/db_export/danawa_new_db_product_benchmarks.json', 'r', encoding='utf-8') as f:
        benchmarks_json = pd.DataFrame(json.load(f))

    products_json = products_json[products_json['category_id'] == 112756].copy()

    prices_json = prices_json.sort_values('crawled_date').drop_duplicates(
        subset=['product_id'], keep='last'
    )
    df = products_json.merge(
        prices_json[['product_id', 'price']],
        left_on='id', right_on='product_id', how='left'
    )
    df = df[df['price'] > 0].copy()

    benchmarks_json = benchmarks_json.drop_duplicates(subset=['product_id'], keep='first')
    df = df.merge(
        benchmarks_json[['product_id', 'cpu_score', 'gpu_score']],
        left_on='id', right_on='product_id', how='left', suffixes=('', '_bench')
    )
    df['cpu_score'] = df['cpu_score'].fillna(0)
    df['gpu_score'] = df['gpu_score'].fillna(0)

    # CSV cpu_id/gpu_id -> Passmark 보완
    csv_id_map = {}
    for _, row in products_csv.iterrows():
        pc = str(row['product_code']).strip()
        csv_id_map[pc] = {
            'cpu_id': str(row['cpu_id']).strip() if pd.notna(row['cpu_id']) else '',
            'gpu_id': str(row['gpu_id']).strip() if pd.notna(row['gpu_id']) else '',
        }
    df['product_code'] = df['product_code'].astype(str).str.strip()
    df['cpu_id'] = df['product_code'].map(lambda x: csv_id_map.get(x, {}).get('cpu_id', ''))
    df['gpu_id'] = df['product_code'].map(lambda x: csv_id_map.get(x, {}).get('gpu_id', ''))

    cpu_map, gpu_map = load_passmark_maps()
    filled = 0
    for idx, row in df.iterrows():
        if row['cpu_score'] == 0 and row['cpu_id'] in cpu_map:
            df.at[idx, 'cpu_score'] = cpu_map[row['cpu_id']]
            filled += 1
        if row['gpu_score'] == 0 and row['gpu_id']:
            gid = row['gpu_id']
            if gid in gpu_map:
                df.at[idx, 'gpu_score'] = gpu_map[gid]
                filled += 1
            else:
                base_gid = gid.split('_CPU')[0]
                if base_gid in gpu_map:
                    df.at[idx, 'gpu_score'] = gpu_map[base_gid]
                    filled += 1
    log(f"  Passmark 보완: {filled}건")

    df['is_overseas'] = df['name'].str.contains('해외|직구|글로벌', na=False, case=False)
    df = df[~df['is_overseas']].copy()
    df = df[(df['price'] >= 500000) & (df['price'] < 10000000)].copy()

    df['has_image'] = df['product_code'].apply(
        lambda x: os.path.exists(os.path.join(IMAGE_DIR, str(x) + '.jpg'))
    )

    # 가격대별 분포
    df['price_range'] = df['price'].apply(get_price_range_name)
    range_counts = df['price_range'].value_counts()

    log(f"  최종 제품 수: {len(df)}")
    log(f"  이미지 있는 제품: {df['has_image'].sum()}")
    log(f"  가격 범위: {df['price'].min():,.0f} ~ {df['price'].max():,.0f}")
    log(f"  CPU 점수 > 0: {(df['cpu_score'] > 0).sum()}")
    log(f"  GPU 점수 > 0: {(df['gpu_score'] > 0).sum()}")
    log(f"  가격대별 분포:")
    for rng_name in PRICE_RANGES:
        cnt = range_counts.get(rng_name, 0)
        log(f"    {rng_name:>8s}: {cnt}개")

    return df


# ============================================================
# 피처 엔지니어링 (강화)
# ============================================================
MANUFACTURER_PATTERNS = [
    ('한성컴퓨터', r'한성컴퓨터|한성'),
    ('주연테크', r'주연테크'),
    ('삼성전자', r'삼성전자|삼성'),
    ('HP', r'^HP\s|HP\s'),
    ('MSI', r'^MSI\s|MSI\s'),
    ('ASUS', r'^ASUS\s|ASUS\s|에이수스'),
    ('DELL', r'^DELL\s|DELL\s|델\s'),
    ('레노버', r'레노버|Lenovo'),
    ('LG전자', r'LG전자|LG\s'),
    ('GIGABYTE', r'GIGABYTE|기가바이트'),
    ('APPLE', r'^APPLE\s|애플|아이맥|맥미니|맥스튜디오'),
]

# v2 강화: 피처 추가
NUMERIC_SPEC_KEYS = [
    '메모리 용량', 'SSD 용량', 'HDD 용량', '파워 출력', '그래픽 메모리',
]
CATEGORICAL_SPEC_KEYS = [
    'CPU 제조사', 'CPU 종류', 'CPU 시리즈', 'CPU 코드명',
    '그래픽 종류', '그래픽 제조사', '그래픽 카드',
    '메모리 타입', '형태', '운영체제',
    '코어 개수', '메인보드 칩셋', 'SSD 형태',
]


def extract_manufacturer(name):
    if not name:
        return 'OTHER'
    for mfr, pattern in MANUFACTURER_PATTERNS:
        if re.search(pattern, str(name), re.IGNORECASE):
            return mfr
    return 'OTHER'


def extract_numeric(value):
    if pd.isna(value) or value is None:
        return 0.0
    value = str(value).replace(',', '')
    if 'TB' in value.upper():
        numbers = re.findall(r'[\d.]+', value)
        if numbers:
            return float(numbers[0]) * 1024
    numbers = re.findall(r'[\d.]+', value)
    if numbers:
        try:
            return float(numbers[0])
        except (ValueError, IndexError):
            return 0.0
    return 0.0


def build_features(df, use_extracted_mfr=False):
    feature_names = ['cpu_score', 'gpu_score']
    for key in NUMERIC_SPEC_KEYS:
        feature_names.append(f'spec_{key}')
    for key in CATEGORICAL_SPEC_KEYS:
        feature_names.append(f'spec_{key}')
    feature_names += ['manufacturer', 'reg_year', 'reg_month']

    encoders = {}
    key_types = {}
    for key in NUMERIC_SPEC_KEYS:
        key_types[key] = 'numeric'
    for key in CATEGORICAL_SPEC_KEYS:
        key_types[key] = 'categorical'

    rows = []
    for _, row in df.iterrows():
        specs = row.get('specifications', {}) or {}
        if isinstance(specs, str):
            try:
                specs = json.loads(specs)
            except (json.JSONDecodeError, TypeError):
                specs = {}

        feat = []
        feat.append(float(row.get('cpu_score', 0) or 0))
        feat.append(float(row.get('gpu_score', 0) or 0))

        for key in NUMERIC_SPEC_KEYS:
            feat.append(extract_numeric(specs.get(key, None)))

        for key in CATEGORICAL_SPEC_KEYS:
            val = specs.get(key, '_MISSING_')
            feat.append(str(val) if val else '_MISSING_')

        if use_extracted_mfr:
            feat.append(extract_manufacturer(row.get('name', '')))
        else:
            mfr = row.get('manufacturer', '_UNKNOWN_')
            feat.append(str(mfr) if mfr else '_UNKNOWN_')

        reg_date = row.get('registered_date')
        if reg_date:
            try:
                dt = pd.to_datetime(reg_date)
                feat.append(dt.year)
                feat.append(dt.month)
            except (ValueError, TypeError):
                feat.extend([2024, 1])
        else:
            feat.extend([2024, 1])

        rows.append(feat)

    raw_df = pd.DataFrame(rows, columns=feature_names)

    le_mfr = LabelEncoder()
    raw_df['manufacturer'] = le_mfr.fit_transform(raw_df['manufacturer'].astype(str))
    encoders['_manufacturer'] = le_mfr

    for key in CATEGORICAL_SPEC_KEYS:
        col = f'spec_{key}'
        le = LabelEncoder()
        raw_df[col] = le.fit_transform(raw_df[col].astype(str))
        encoders[key] = le

    feature_matrix = raw_df.values.astype(np.float32)
    scaler = StandardScaler()
    feature_matrix = scaler.fit_transform(feature_matrix)

    config = {
        'feature_names': feature_names,
        'encoders': encoders,
        'le_mfr': le_mfr,
        'scaler': scaler,
        'key_types': key_types,
        'numeric_spec_keys': NUMERIC_SPEC_KEYS,
        'categorical_spec_keys': CATEGORICAL_SPEC_KEYS,
    }
    return feature_matrix.astype(np.float32), config


# ============================================================
# Dataset
# ============================================================
class PriceDataset(Dataset):
    def __init__(self, features, prices, product_codes, img_transform):
        self.features = torch.tensor(features, dtype=torch.float32)
        self.prices = torch.tensor(prices, dtype=torch.float32)
        self.product_codes = product_codes
        self.transform = img_transform

    def __len__(self):
        return len(self.prices)

    def __getitem__(self, idx):
        pc = self.product_codes[idx]
        img_path = os.path.join(IMAGE_DIR, f"{pc}.jpg")
        try:
            image = Image.open(img_path).convert('RGB')
            image = self.transform(image)
        except (FileNotFoundError, OSError):
            image = torch.zeros(3, 224, 224)
        return image, self.features[idx], self.prices[idx]


# ============================================================
# 가중 손실 함수
# ============================================================
class RangeWeightedLoss(nn.Module):
    """가격대별 가중 손실: 특정 구간의 에러에 더 큰 가중치 부여"""

    def __init__(self, base_criterion, price_transform, sample_prices_raw, range_weights):
        super().__init__()
        self.base_criterion = base_criterion
        self.price_transform = price_transform

        # 샘플별 가중치 미리 계산
        weights = np.ones(len(sample_prices_raw), dtype=np.float32)
        for i, price in enumerate(sample_prices_raw):
            rng = get_price_range_name(price)
            weights[i] = range_weights.get(rng, 1.0)

        # 정규화 (평균 = 1.0)
        weights = weights / weights.mean()
        self.sample_weights = torch.tensor(weights, dtype=torch.float32)

    def forward(self, preds, targets, indices):
        # 개별 손실 계산
        losses = torch.abs(preds - targets)  # L1 기반
        if isinstance(self.base_criterion, nn.MSELoss):
            losses = (preds - targets) ** 2
        elif isinstance(self.base_criterion, nn.HuberLoss):
            delta = self.base_criterion.delta
            abs_diff = torch.abs(preds - targets)
            losses = torch.where(
                abs_diff <= delta,
                0.5 * (preds - targets) ** 2,
                delta * (abs_diff - 0.5 * delta)
            )

        # 가중치 적용
        w = self.sample_weights[indices].to(preds.device)
        weighted_loss = (losses * w).mean()
        return weighted_loss


# ============================================================
# Dataset (인덱스 포함)
# ============================================================
class PriceDatasetWithIndex(Dataset):
    def __init__(self, features, prices, product_codes, img_transform, indices):
        self.features = torch.tensor(features, dtype=torch.float32)
        self.prices = torch.tensor(prices, dtype=torch.float32)
        self.product_codes = product_codes
        self.transform = img_transform
        self.indices = indices  # 원본 df 인덱스 (가중치 매핑용)

    def __len__(self):
        return len(self.prices)

    def __getitem__(self, idx):
        pc = self.product_codes[idx]
        img_path = os.path.join(IMAGE_DIR, f"{pc}.jpg")
        try:
            image = Image.open(img_path).convert('RGB')
            image = self.transform(image)
        except (FileNotFoundError, OSError):
            image = torch.zeros(3, 224, 224)
        return image, self.features[idx], self.prices[idx], self.indices[idx]


# ============================================================
# 오버샘플링 인덱스 생성
# ============================================================
def build_oversampled_indices(train_idx, prices):
    """소수 구간 오버샘플링: 300만+ 3배, 50~100만 1.5배"""
    oversampled = list(train_idx)
    for i in train_idx:
        price = prices[i]
        if price >= 3000000:
            oversampled.extend([i] * 2)  # 3배 (원본 + 2복제)
        elif price < 1000000:
            # 50% 확률로 복제 (1.5배)
            if np.random.random() < 0.5:
                oversampled.append(i)
    np.random.shuffle(oversampled)
    return np.array(oversampled)


# ============================================================
# 단일 모델 학습
# ============================================================
def train_single_model(
    mcfg, df, train_idx, val_idx,
    features_standard, features_extracted,
    config_standard, config_extracted,
):
    name = mcfg['name']
    use_extracted = mcfg['use_extracted_mfr']
    price_transform = mcfg['price_transform']
    loss_type = mcfg['loss']
    lr = mcfg['lr']
    epochs = mcfg['epochs']
    freeze_epochs = mcfg['freeze_epochs']
    augment = mcfg['augment']
    range_weights = mcfg['range_weights']

    log_separator()
    log(f"  모델: {name.upper()}")
    log(f"  가격변환: {price_transform} | 손실함수: {loss_type} | LR: {lr}")
    log(f"  제조사: {'추출' if use_extracted else '원본'} | 증강: {augment}")
    log(f"  에폭: {epochs} (동결: {freeze_epochs})")
    log(f"  구간가중: {range_weights}")
    log_separator('-')

    features = features_extracted if use_extracted else features_standard
    config = config_extracted if use_extracted else config_standard
    spec_dim = features.shape[1]

    prices_raw = df['price'].values.astype(np.float64)
    if price_transform == 'log':
        prices = np.log1p(prices_raw / 10000.0).astype(np.float32)
    else:
        prices = (prices_raw / 10000.0).astype(np.float32)

    product_codes = df['product_code'].values

    # 오버샘플링
    oversampled_train_idx = build_oversampled_indices(train_idx, prices_raw)
    log(f"  오버샘플링: {len(train_idx)} -> {len(oversampled_train_idx)}")

    train_features = features[oversampled_train_idx]
    val_features = features[val_idx]
    train_prices = prices[oversampled_train_idx]
    val_prices = prices[val_idx]
    train_codes = product_codes[oversampled_train_idx]
    val_codes = product_codes[val_idx]
    val_prices_raw = prices_raw[val_idx]
    train_original_indices = np.arange(len(oversampled_train_idx))

    # Transforms
    val_tf = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
    ])
    if augment == 'strong':
        train_tf = transforms.Compose([
            transforms.Resize((256, 256)),
            transforms.RandomCrop(224),
            transforms.RandomHorizontalFlip(),
            transforms.ColorJitter(brightness=0.3, contrast=0.3, saturation=0.2),
            transforms.RandomGrayscale(p=0.05),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
        ])
    else:
        train_tf = transforms.Compose([
            transforms.Resize((256, 256)),
            transforms.RandomCrop(224),
            transforms.RandomHorizontalFlip(),
            transforms.ColorJitter(brightness=0.2, contrast=0.2),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
        ])

    train_ds = PriceDatasetWithIndex(
        train_features, train_prices, train_codes, train_tf, train_original_indices
    )
    val_ds = PriceDataset(val_features, val_prices, val_codes, val_tf)
    train_loader = DataLoader(train_ds, batch_size=BATCH_SIZE, shuffle=True,
                              num_workers=0, pin_memory=True)
    val_loader = DataLoader(val_ds, batch_size=BATCH_SIZE, shuffle=False,
                            num_workers=0, pin_memory=True)

    # 모델
    model = MultiModalPriceModel(spec_input_dim=spec_dim).to(DEVICE)

    # 기본 손실함수
    if loss_type == 'mse':
        base_criterion = nn.MSELoss(reduction='none')
    elif loss_type == 'huber':
        delta = 0.5 if price_transform == 'log' else 30.0
        base_criterion = nn.HuberLoss(delta=delta, reduction='none')
    else:
        base_criterion = nn.MSELoss(reduction='none')

    # 가중 손실: 오버샘플링된 train 데이터 기준
    train_prices_raw_oversampled = prices_raw[oversampled_train_idx]
    sample_range_weights = np.ones(len(oversampled_train_idx), dtype=np.float32)
    for i, price in enumerate(train_prices_raw_oversampled):
        rng = get_price_range_name(price)
        sample_range_weights[i] = range_weights.get(rng, 1.0)
    sample_range_weights = sample_range_weights / sample_range_weights.mean()
    sample_range_weights_t = torch.tensor(sample_range_weights, dtype=torch.float32).to(DEVICE)

    # Optimizer
    backbone_params = list(model.image_backbone.parameters())
    other_params = [p for n, p in model.named_parameters()
                    if not n.startswith('image_backbone')]
    optimizer = torch.optim.AdamW([
        {'params': backbone_params, 'lr': lr * 0.1},
        {'params': other_params, 'lr': lr},
    ], weight_decay=1e-4)

    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
    scaler_amp = torch.amp.GradScaler('cuda', enabled=(DEVICE.type == 'cuda'))

    # 초기 동결
    for p in backbone_params:
        p.requires_grad = False

    best_val_metric = -1
    best_epoch = 0
    patience_counter = 0
    patience = 15
    model_path = f'{OUTPUT_PREFIX}_{name}.pth'
    config_path = f'{OUTPUT_PREFIX}_{name}_config.pkl'

    total_start = time.time()

    for epoch in range(1, epochs + 1):
        epoch_start = time.time()

        if epoch == freeze_epochs + 1:
            log(f"  --- Backbone 동결 해제 (epoch {epoch}) ---")
            for p in backbone_params:
                p.requires_grad = True

        # === Train ===
        model.train()
        train_loss = 0.0
        train_n = 0
        for images, feats, targets, batch_indices in train_loader:
            images = images.to(DEVICE, non_blocking=True)
            feats = feats.to(DEVICE, non_blocking=True)
            targets = targets.to(DEVICE, non_blocking=True)
            batch_indices = batch_indices.to(DEVICE, non_blocking=True)

            optimizer.zero_grad(set_to_none=True)
            with torch.amp.autocast('cuda', enabled=(DEVICE.type == 'cuda')):
                preds, _ = model(images, feats)
                # 개별 손실 + 가중치
                per_sample_loss = base_criterion(preds, targets)
                w = sample_range_weights_t[batch_indices.long()]
                loss = (per_sample_loss * w).mean()

            scaler_amp.scale(loss).backward()
            scaler_amp.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
            scaler_amp.step(optimizer)
            scaler_amp.update()

            train_loss += loss.item() * len(targets)
            train_n += len(targets)

        scheduler.step()
        avg_train = train_loss / train_n

        # === Validation ===
        model.eval()
        val_loss = 0.0
        val_n = 0
        all_preds_raw = []

        with torch.no_grad():
            for images, feats, targets in val_loader:
                images = images.to(DEVICE, non_blocking=True)
                feats = feats.to(DEVICE, non_blocking=True)
                targets = targets.to(DEVICE, non_blocking=True)

                with torch.amp.autocast('cuda', enabled=(DEVICE.type == 'cuda')):
                    preds, _ = model(images, feats)
                    loss = base_criterion(preds, targets).mean()

                val_loss += loss.item() * len(targets)
                val_n += len(targets)

                p = preds.cpu().numpy().astype(np.float64)
                if price_transform == 'log':
                    p = np.expm1(p) * 10000
                else:
                    p = p * 10000
                all_preds_raw.extend(p)

        avg_val = val_loss / val_n
        preds_arr = np.array(all_preds_raw, dtype=np.float64)
        targets_arr = val_prices_raw.astype(np.float64)

        mask = targets_arr > 0
        pct_errors = np.abs(preds_arr[mask] - targets_arr[mask]) / targets_arr[mask] * 100
        within_10 = (pct_errors <= 10).mean() * 100
        within_20 = (pct_errors <= 20).mean() * 100
        mape = pct_errors.mean()

        ss_res = np.sum((preds_arr[mask] - targets_arr[mask]) ** 2)
        ss_tot = np.sum((targets_arr[mask] - targets_arr[mask].mean()) ** 2)
        r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0

        elapsed = time.time() - epoch_start
        total_elapsed = time.time() - total_start
        eta = (total_elapsed / epoch) * (epochs - epoch)

        phase = "FRZ" if epoch <= freeze_epochs else "FT "
        marker = ""

        if within_20 > best_val_metric:
            best_val_metric = within_20
            best_epoch = epoch
            patience_counter = 0
            torch.save(model.state_dict(), model_path)
            with open(config_path, 'wb') as f:
                pickle.dump(config, f)
            marker = " *"
        else:
            patience_counter += 1

        log(f"  [{phase}] Epoch {epoch:3d}/{epochs} | "
            f"Loss: {avg_train:.3f}/{avg_val:.3f} | "
            f"MAPE: {mape:5.1f}% | "
            f"+-10%: {within_10:5.1f}% | +-20%: {within_20:5.1f}% | "
            f"R2: {r2:.3f} | "
            f"{elapsed:.0f}s (ETA {format_time(eta)}){marker}")

        if patience_counter >= patience:
            log(f"  Early stopping (best: epoch {best_epoch}, +-20%: {best_val_metric:.1f}%)")
            break

    log(f"  저장: {model_path} (best epoch {best_epoch}, +-20%: {best_val_metric:.1f}%)")
    log()

    # 최적 모델 로드 후 val 예측
    model.load_state_dict(torch.load(model_path, map_location=DEVICE, weights_only=False))
    model.eval()
    final_preds = []
    with torch.no_grad():
        for images, feats, _ in val_loader:
            images = images.to(DEVICE, non_blocking=True)
            feats = feats.to(DEVICE, non_blocking=True)
            with torch.amp.autocast('cuda', enabled=(DEVICE.type == 'cuda')):
                preds, _ = model(images, feats)
            p = preds.cpu().numpy().astype(np.float64)
            if price_transform == 'log':
                p = np.expm1(p) * 10000
            else:
                p = p * 10000
            final_preds.extend(p)

    return np.array(final_preds, dtype=np.float64), model_path, config_path


# ============================================================
# 앙상블 가중치 최적화
# ============================================================
def optimize_weights(preds_dict, targets):
    model_names = list(preds_dict.keys())
    optimal_weights = {}

    for rng_name, (lo, hi) in PRICE_RANGES.items():
        mask = (targets >= lo) & (targets < hi)
        n = mask.sum()

        if n < 5:
            optimal_weights[rng_name] = {k: 0.25 for k in model_names}
            continue

        rng_preds = {k: v[mask] for k, v in preds_dict.items()}
        rng_targets = targets[mask]

        def objective(w):
            w = np.abs(w)
            w_sum = w.sum()
            if w_sum == 0:
                w = np.ones_like(w)
                w_sum = w.sum()
            w = w / w_sum
            ensemble = sum(rng_preds[k] * w[i] for i, k in enumerate(model_names))
            pct_err = np.abs(ensemble - rng_targets) / np.maximum(rng_targets, 1) * 100
            penalty = np.where(pct_err > 20, pct_err * 2, pct_err)
            return penalty.mean()

        best_score = float('inf')
        best_w = np.array([0.25] * len(model_names))

        inits = [
            [0.25] * len(model_names),
            [0.4, 0.2, 0.2, 0.2],
            [0.2, 0.4, 0.2, 0.2],
            [0.2, 0.2, 0.4, 0.2],
            [0.2, 0.2, 0.2, 0.4],
            [0.1, 0.3, 0.3, 0.3],
            [0.3, 0.3, 0.3, 0.1],
            [0.5, 0.2, 0.2, 0.1],
            [0.1, 0.2, 0.2, 0.5],
        ]
        for x0 in inits:
            result = minimize(objective, x0=x0, method='Nelder-Mead',
                              options={'maxiter': 3000, 'xatol': 1e-5})
            if result.fun < best_score:
                best_score = result.fun
                best_w = np.abs(result.x)
                best_w = best_w / best_w.sum()

        optimal_weights[rng_name] = {
            k: round(float(best_w[i]), 3) for i, k in enumerate(model_names)
        }

    return optimal_weights


def evaluate_ensemble(preds_dict, targets, weights_dict):
    model_names = list(preds_dict.keys())
    ensemble_preds = np.zeros_like(targets, dtype=np.float64)

    for i, t in enumerate(targets):
        rng = get_price_range_name(t)
        w = weights_dict[rng]
        ensemble_preds[i] = sum(preds_dict[k][i] * w[k] for k in model_names)

    mask = targets > 0
    pct_errors = np.abs(ensemble_preds[mask] - targets[mask]) / targets[mask] * 100
    within_10 = (pct_errors <= 10).mean() * 100
    within_20 = (pct_errors <= 20).mean() * 100
    within_30 = (pct_errors <= 30).mean() * 100
    mape = pct_errors.mean()
    median_err = np.median(pct_errors)

    ss_res = np.sum((ensemble_preds[mask] - targets[mask]) ** 2)
    ss_tot = np.sum((targets[mask] - targets[mask].mean()) ** 2)
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0

    return {
        'within_10': within_10,
        'within_20': within_20,
        'within_30': within_30,
        'mape': mape,
        'median_err': median_err,
        'r2': r2,
        'preds': ensemble_preds,
        'errors': pct_errors,
    }


# ============================================================
# 메인
# ============================================================
def main():
    log_separator('=')
    log("  가격 예측 모델 학습 v2 (피처 강화 + 구간 가중 + 오버샘플링)")
    log_separator('=')
    log(f"Device: {DEVICE}")
    if torch.cuda.is_available():
        log(f"GPU: {torch.cuda.get_device_name()}")
        log(f"VRAM: {torch.cuda.get_device_properties(0).total_memory / 1e9:.1f} GB")
    log()

    df = load_data()
    log()

    log("피처 엔지니어링 (v2 강화)...")
    features_standard, config_standard = build_features(df, use_extracted_mfr=False)
    features_extracted, config_extracted = build_features(df, use_extracted_mfr=True)
    log(f"  피처 수: {features_standard.shape[1]} (v1: 16 -> v2: {features_standard.shape[1]})")
    log(f"  피처: {config_standard['feature_names']}")
    log()

    # Train/Val (층화 분할)
    prices = df['price'].values
    price_bins = pd.qcut(prices, q=5, labels=False, duplicates='drop')
    indices = np.arange(len(df))
    train_idx, val_idx = train_test_split(
        indices, test_size=0.2, random_state=SEED, stratify=price_bins
    )
    log(f"Train: {len(train_idx)} | Val: {len(val_idx)}")
    log()

    # 4개 모델 순차 학습
    all_val_preds = {}
    total_start = time.time()

    for i, mcfg in enumerate(MODEL_CONFIGS):
        log_separator('=')
        log(f"[{i+1}/{len(MODEL_CONFIGS)}] {mcfg['name'].upper()} 모델 학습")

        val_preds, model_path, config_path = train_single_model(
            mcfg, df, train_idx, val_idx,
            features_standard, features_extracted,
            config_standard, config_extracted,
        )
        all_val_preds[mcfg['name']] = val_preds
        elapsed = time.time() - total_start
        log(f"  누적: {format_time(elapsed)}")
        log()

    # 앙상블 가중치 최적화
    log_separator('=')
    log("앙상블 가중치 최적화...")
    val_targets = prices[val_idx].astype(np.float64)
    optimal_weights = optimize_weights(all_val_preds, val_targets)

    log("\n최적 가중치:")
    for rng_name, w in optimal_weights.items():
        w_str = ' | '.join(f"{k}:{v:.3f}" for k, v in w.items())
        log(f"  {rng_name:>8s}: {w_str}")

    # 개별 모델 성능
    log()
    log_separator('=')
    log("개별 모델 성능 (Val)")
    log_separator('-')
    for mname, preds in all_val_preds.items():
        mask = val_targets > 0
        errs = np.abs(preds[mask] - val_targets[mask]) / val_targets[mask] * 100
        w10 = (errs <= 10).mean() * 100
        w20 = (errs <= 20).mean() * 100
        ss_res = np.sum((preds[mask] - val_targets[mask]) ** 2)
        ss_tot = np.sum((val_targets[mask] - val_targets[mask].mean()) ** 2)
        r2 = 1 - ss_res / ss_tot
        log(f"  {mname:>4s}: MAPE={errs.mean():.1f}% | +-10%={w10:.1f}% | +-20%={w20:.1f}% | R2={r2:.3f}")

    # 앙상블 최종 결과
    log()
    log_separator('=')
    log("앙상블 최종 결과 (Val)")
    log_separator('=')
    result = evaluate_ensemble(all_val_preds, val_targets, optimal_weights)
    log(f"  MAPE:      {result['mape']:.2f}%")
    log(f"  Median:    {result['median_err']:.2f}%")
    log(f"  +-10%: {result['within_10']:.1f}%")
    log(f"  +-20%: {result['within_20']:.1f}%")
    log(f"  +-30%: {result['within_30']:.1f}%")
    log(f"  R2:        {result['r2']:.4f}")

    # 가격대별 상세
    log()
    log("가격대별 앙상블 정확도:")
    for rng_name, (lo, hi) in PRICE_RANGES.items():
        rng_mask = (val_targets >= lo) & (val_targets < hi)
        n = rng_mask.sum()
        if n > 0:
            rng_preds = result['preds'][rng_mask]
            rng_tgt = val_targets[rng_mask]
            rng_errs = np.abs(rng_preds - rng_tgt) / rng_tgt * 100
            w20 = (rng_errs <= 20).mean() * 100
            log(f"  {rng_name:>8s}: MAPE={rng_errs.mean():.1f}%, +-20%={w20:.1f}% (n={n})")

    # v1 대비 비교
    log()
    log_separator('=')
    log("v1 대비 변경점:")
    log(f"  피처: 16 -> {features_standard.shape[1]} (+코어,CPU시리즈/코드명,메인보드,SSD형태,그래픽카드,운영체제)")
    log(f"  손실: 구간별 가중 손실 적용")
    log(f"  데이터: 300만+ 3배, 50~100만 1.5배 오버샘플링")

    # web_app.py 가중치 코드
    log()
    log_separator('=')
    log("web_app.py에 적용할 가중치:")
    log_separator('-')
    for rng_name, w in optimal_weights.items():
        log(f"# {rng_name}: {w}")

    total_time = time.time() - total_start
    log()
    log_separator('=')
    log(f"전체 완료! 소요: {format_time(total_time)}")
    log(f"모델 파일:")
    for mcfg in MODEL_CONFIGS:
        log(f"  - {OUTPUT_PREFIX}_{mcfg['name']}.pth / _config.pkl")
    log_separator('=')


if __name__ == '__main__':
    main()
