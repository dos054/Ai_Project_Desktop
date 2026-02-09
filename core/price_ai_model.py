# -*- coding: utf-8 -*-
"""
가격 예측 모델 아키텍처
- 이미지 브랜치: EfficientNet-B0 (1280차원)
- 스펙 브랜치: MLP (입력 → 512 → 256)
- 퓨전: Cross-Attention + concat → 가격 예측
"""

import torch
import torch.nn as nn
from torchvision import models


class CrossAttention(nn.Module):
    """Cross-Attention: 이미지 피처가 스펙 피처에 attend"""

    def __init__(self, dim_q, dim_kv, num_heads=4, dropout=0.1):
        super().__init__()
        self.num_heads = num_heads
        self.head_dim = dim_q // num_heads
        assert dim_q % num_heads == 0

        self.q_proj = nn.Linear(dim_q, dim_q)
        self.k_proj = nn.Linear(dim_kv, dim_q)
        self.v_proj = nn.Linear(dim_kv, dim_q)
        self.out_proj = nn.Linear(dim_q, dim_q)
        self.dropout = nn.Dropout(dropout)
        self.scale = self.head_dim ** -0.5

    def forward(self, query, key_value):
        B = query.size(0)
        # query: (B, dim_q), key_value: (B, dim_kv)
        # Add sequence dim
        q = self.q_proj(query).unsqueeze(1)  # (B, 1, dim_q)
        k = self.k_proj(key_value).unsqueeze(1)  # (B, 1, dim_q)
        v = self.v_proj(key_value).unsqueeze(1)  # (B, 1, dim_q)

        # Multi-head reshape
        q = q.view(B, 1, self.num_heads, self.head_dim).transpose(1, 2)
        k = k.view(B, 1, self.num_heads, self.head_dim).transpose(1, 2)
        v = v.view(B, 1, self.num_heads, self.head_dim).transpose(1, 2)

        attn = (q @ k.transpose(-2, -1)) * self.scale
        attn = attn.softmax(dim=-1)
        attn = self.dropout(attn)

        out = (attn @ v).transpose(1, 2).contiguous().view(B, -1)
        return self.out_proj(out)


class MultiModalPriceModel(nn.Module):
    """
    멀티모달 가격 예측 모델
    - 이미지: EfficientNet-B0 → 256차원
    - 스펙: MLP → 256차원
    - 퓨전: Cross-Attention + concat → 가격
    """

    def __init__(self, spec_input_dim, hidden_dim=256, dropout=0.3):
        super().__init__()
        self.spec_input_dim = spec_input_dim

        # === 이미지 브랜치: EfficientNet-B0 ===
        efficientnet = models.efficientnet_b0(weights=models.EfficientNet_B0_Weights.DEFAULT)
        # EfficientNet-B0 features output: 1280
        self.image_backbone = efficientnet.features
        self.image_pool = nn.AdaptiveAvgPool2d(1)
        self.image_proj = nn.Sequential(
            nn.Linear(1280, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
        )

        # === 스펙 브랜치: MLP ===
        self.spec_branch = nn.Sequential(
            nn.Linear(spec_input_dim, 512),
            nn.BatchNorm1d(512),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(512, hidden_dim),
            nn.BatchNorm1d(hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
        )

        # === Cross-Attention 퓨전 ===
        self.cross_attn = CrossAttention(
            dim_q=hidden_dim, dim_kv=hidden_dim, num_heads=4, dropout=dropout
        )
        self.attn_norm = nn.LayerNorm(hidden_dim)

        # === 최종 예측 헤드 ===
        self.head = nn.Sequential(
            nn.Linear(hidden_dim * 2, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout * 0.5),
            nn.Linear(hidden_dim, 64),
            nn.ReLU(),
            nn.Linear(64, 1),
        )

    def forward(self, image, spec_features):
        # 이미지 브랜치
        img_feat = self.image_backbone(image)
        img_feat = self.image_pool(img_feat).flatten(1)  # (B, 1280)
        img_feat = self.image_proj(img_feat)  # (B, 256)

        # 스펙 브랜치
        spec_feat = self.spec_branch(spec_features)  # (B, 256)

        # Cross-Attention: 이미지가 스펙에 attend
        attn_out = self.cross_attn(img_feat, spec_feat)  # (B, 256)
        attn_out = self.attn_norm(attn_out + img_feat)  # residual

        # Concat + 예측
        fused = torch.cat([attn_out, spec_feat], dim=1)  # (B, 512)
        price = self.head(fused)  # (B, 1)

        return price.squeeze(1), fused
