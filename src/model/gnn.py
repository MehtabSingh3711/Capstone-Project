"""Small deterministic GraphSAGE model implemented with plain PyTorch."""

from __future__ import annotations

import torch
from torch import nn
from torch.nn import functional as F


class SAGEConv(nn.Module):
    """Mean-neighbor GraphSAGE layer for a ``[2, edges]`` edge index."""

    def __init__(self, in_channels: int, out_channels: int) -> None:
        super().__init__()
        self.self_linear = nn.Linear(in_channels, out_channels)
        self.neighbor_linear = nn.Linear(in_channels, out_channels, bias=False)

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        if edge_index.numel() == 0:
            aggregate = torch.zeros_like(x)
        else:
            source, target = edge_index
            aggregate = torch.zeros_like(x)
            aggregate.index_add_(0, target, x[source])
            degree = torch.zeros(x.shape[0], dtype=x.dtype, device=x.device)
            degree.index_add_(0, target, torch.ones_like(target, dtype=x.dtype))
            aggregate = aggregate / degree.clamp_min_(1).unsqueeze(1)
        return self.self_linear(x) + self.neighbor_linear(aggregate)


class GraphSAGE(nn.Module):
    """Two-layer node classifier; unknown labels are excluded by the trainer."""

    def __init__(
        self,
        in_channels: int,
        hidden_channels: int = 64,
        out_channels: int = 2,
        dropout: float = 0.2,
    ) -> None:
        super().__init__()
        if in_channels < 1 or hidden_channels < 1 or out_channels < 2:
            raise ValueError("channel counts must be positive (out_channels >= 2)")
        if not 0 <= dropout < 1:
            raise ValueError("dropout must be in [0, 1)")
        self.conv1 = SAGEConv(in_channels, hidden_channels)
        self.conv2 = SAGEConv(hidden_channels, out_channels)
        self.dropout = dropout

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        x = F.relu(self.conv1(x, edge_index))
        x = F.dropout(x, p=self.dropout, training=self.training)
        return self.conv2(x, edge_index)
