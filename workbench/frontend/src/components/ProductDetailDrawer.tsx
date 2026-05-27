import { Card, Descriptions, Drawer, Empty, Image, Progress, Space, Tag, Typography } from 'antd';
import { useEffect, useState } from 'react';
import { mockCandidates } from '../mock/products';
import type { Product, SourcingCandidate } from '../types/product';
import { Sourcing1688Panel } from './Sourcing1688Panel';

const { Title, Text } = Typography;

type Props = {
  open: boolean;
  product?: Product;
  searched: boolean;
  activeCandidate?: SourcingCandidate;
  activeTab: 'search' | 'detail';
  onClose: () => void;
  onSearch: () => void;
  onOpenCandidateDetail: (candidate: SourcingCandidate) => void;
  onBackToSearch: () => void;
  onSelectCandidate: (product: Product, candidate: SourcingCandidate) => void;
};

function DrawerProductImage({ product }: { product: Product }) {
  const [broken, setBroken] = useState(false);

  useEffect(() => {
    setBroken(false);
  }, [product.mainImageUrl]);

  return (
    <div className={`drawer-product-image product-thumb-${product.imageTone}`}>
      {product.mainImageUrl && !broken ? (
        <Image
          alt={product.titleEn || product.title}
          height="100%"
          preview={{ mask: '预览商品主图' }}
          referrerPolicy="no-referrer"
          src={product.mainImageUrl}
          width="100%"
          onError={() => setBroken(true)}
        />
      ) : (
        <span>云启商品图</span>
      )}
    </div>
  );
}

function formatNumber(value?: number | null) {
  if (value === undefined || value === null || Number.isNaN(value)) return '暂无';
  if (value >= 1000000) return `${(value / 1000000).toFixed(1)}M`;
  if (value >= 1000) return `${(value / 1000).toFixed(1)}K`;
  return value.toLocaleString();
}

function formatMoney(value?: number | null) {
  if (value === undefined || value === null || Number.isNaN(value)) return '暂无';
  if (value >= 1000000) return `$${(value / 1000000).toFixed(1)}M`;
  if (value >= 1000) return `$${(value / 1000).toFixed(1)}K`;
  return `$${value.toLocaleString()}`;
}

function formatPercent(value?: number | null) {
  if (value === undefined || value === null || Number.isNaN(value)) return 0;
  return Math.round(Math.max(0, Math.min(1, value)) * 100);
}

function recommendationTone(value?: string) {
  if (value === '推荐上架') return 'green';
  if (value === '谨慎上架') return 'gold';
  if (value === '不建议') return 'red';
  return 'blue';
}

function readableCompetitionLevel(value?: string) {
  const labels: Record<string, string> = {
    low_competition_high_demand: '低竞争高需求',
    demand_exists_needs_differentiation: '有需求但要差异化',
    saturated_strong_competition: '强竞争拥挤',
    weak_demand_signal: '需求信号弱',
    full_managed_price_advantage_blocked: '全托压价风险',
  };
  return value ? labels[value] || value : '待验证';
}

function splitMissingFields(value?: string) {
  if (!value) return [];
  return value
    .split('|')
    .map((item) => item.trim())
    .filter(Boolean)
    .slice(0, 8);
}

function ValidationEvidencePanel({ product }: { product: Product }) {
  const analysis = product.competitionAnalysis;

  if (!analysis) {
    return (
      <Card
        className="validation-evidence-card validation-evidence-empty"
        title={
          <Space>
            <span>Temu 前端验证</span>
            <Tag>待验证</Tag>
          </Space>
        }
      >
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description="还没有绑定 Temu 竞品分析结果"
        />
        <Text type="secondary">
          运行前端竞品分析后，这里会显示选品助手面板数量、强竞品数量、缺失字段和推荐原因。
        </Text>
      </Card>
    );
  }

  const confidence = formatPercent(analysis.avgAnalysisConfidence);
  const binding = formatPercent(analysis.avgPanelBindingScore);
  const completeness = Math.round(analysis.avgAssistantDataCompletenessScore ?? 0);
  const missingFields = splitMissingFields(analysis.assistantMissingFieldSummary);
  const hasAssistantPanels = (analysis.assistantPanelsCaptured ?? 0) > 0;

  return (
    <Card
      className="validation-evidence-card"
      title={
        <Space>
          <span>Temu 前端验证</span>
          <Tag color={recommendationTone(analysis.recommendation)}>
            {analysis.recommendation || '继续观察'}
          </Tag>
          {analysis.blockedBySecurity ? <Tag color="red">遇到验证</Tag> : null}
        </Space>
      }
    >
      <div className="validation-score-row">
        <div>
          <Text type="secondary">潜力指数</Text>
          <strong>{analysis.potentialScore ?? product.potentialScore ?? '-'}</strong>
        </div>
        <div>
          <Text type="secondary">竞争状态</Text>
          <strong>{readableCompetitionLevel(analysis.competitionLevel)}</strong>
        </div>
        <div>
          <Text type="secondary">搜索词</Text>
          <strong>{analysis.searchTerms?.split('|')[0]?.trim() || product.searchKeyword || '待生成'}</strong>
        </div>
      </div>

      <div className="validation-metric-grid">
        <div>
          <Text type="secondary">前端商品卡</Text>
          <strong>{formatNumber(analysis.temuCardsCaptured)}</strong>
        </div>
        <div>
          <Text type="secondary">助手面板</Text>
          <strong>{formatNumber(analysis.assistantPanelsCaptured)}</strong>
        </div>
        <div>
          <Text type="secondary">相关竞品</Text>
          <strong>{formatNumber(analysis.relevantCompetitorCount)}</strong>
        </div>
        <div>
          <Text type="secondary">强竞品</Text>
          <strong>{formatNumber(analysis.strongCompetitorCount)}</strong>
        </div>
        <div>
          <Text type="secondary">全托相关</Text>
          <strong>{formatNumber(analysis.fullManagedRelevantCompetitorCount)}</strong>
        </div>
        <div>
          <Text type="secondary">全托强竞品</Text>
          <strong>{formatNumber(analysis.fullManagedStrongCompetitorCount)}</strong>
        </div>
        <div>
          <Text type="secondary">周销量估算</Text>
          <strong>{formatNumber(analysis.relevantWeeklySalesEstimate)}</strong>
        </div>
        <div>
          <Text type="secondary">GMV估算</Text>
          <strong>{formatMoney(analysis.relevantTotalGmvUsdEstimate)}</strong>
        </div>
      </div>

      <div className="validation-progress-grid">
        <div>
          <div className="validation-progress-label">
            <span>面板绑定</span>
            <span>{binding}%</span>
          </div>
          <Progress percent={binding} size="small" showInfo={false} />
        </div>
        <div>
          <div className="validation-progress-label">
            <span>数据完整度</span>
            <span>{completeness}%</span>
          </div>
          <Progress percent={completeness} size="small" showInfo={false} strokeColor="#059669" />
        </div>
        <div>
          <div className="validation-progress-label">
            <span>综合置信度</span>
            <span>{confidence}%</span>
          </div>
          <Progress percent={confidence} size="small" showInfo={false} strokeColor="#7c3aed" />
        </div>
      </div>

      <div className="validation-reason-box">
        <Text strong>选择原因</Text>
        <p>{analysis.reason || '暂无自动判断原因，等待下一次 Temu 前端验证。'}</p>
      </div>

      <div className="validation-chip-section">
        <Text strong>缺失字段</Text>
        <div className="validation-chip-list">
          {missingFields.length ? (
            missingFields.map((field) => <Tag key={field}>{field}</Tag>)
          ) : !hasAssistantPanels ? (
            <Tag color="orange">选品助手未读取</Tag>
          ) : (
            <Tag color="green">关键字段完整</Tag>
          )}
        </div>
      </div>

      {analysis.topCompetitorExamples ? (
        <div className="validation-competitor-examples">
          <Text strong>相似链接摘要</Text>
          <p>{analysis.topCompetitorExamples}</p>
        </div>
      ) : null}

      {analysis.fullManagedCompetitorExamples ? (
        <div className="validation-competitor-examples">
          <Text strong>全托管竞品摘要</Text>
          <p>{analysis.fullManagedCompetitorExamples}</p>
        </div>
      ) : null}
    </Card>
  );
}

export function ProductDetailDrawer({
  open,
  product,
  searched,
  activeCandidate,
  activeTab,
  onClose,
  onSearch,
  onOpenCandidateDetail,
  onBackToSearch,
  onSelectCandidate,
}: Props) {
  if (!product) return null;

  return (
    <Drawer
      className="product-detail-drawer"
      width="80vw"
      open={open}
      onClose={onClose}
      title={
        <Space>
          <span>商品详情</span>
          <Tag color={product.status === 'sourced' ? 'green' : 'gold'}>
            {product.status === 'sourced' ? '已找到货源' : '待找品'}
          </Tag>
        </Space>
      }
    >
      <div className="drawer-layout">
        <aside className="drawer-product-side">
          <DrawerProductImage product={product} />
          <Title level={4}>{product.title}</Title>
          <Text type="secondary">原始行：{product.sourceRow} · {product.category}</Text>
          <Descriptions column={2} className="product-descriptions">
            <Descriptions.Item label="价格">¥{product.price.toFixed(2)}</Descriptions.Item>
            <Descriptions.Item label="销量">{product.sales.toLocaleString()}</Descriptions.Item>
            <Descriptions.Item label="GMV">${(product.gmv / 1000).toFixed(1)}k</Descriptions.Item>
            <Descriptions.Item label="评论数">
              {product.reviewCount.toLocaleString()}
            </Descriptions.Item>
            <Descriptions.Item label="上架时间">{product.listedAt}</Descriptions.Item>
            <Descriptions.Item label="增长率">+{product.growthRate}%</Descriptions.Item>
          </Descriptions>
        </aside>

        <main className="drawer-sourcing-side">
          <ValidationEvidencePanel product={product} />
          <Sourcing1688Panel
            product={product}
            candidates={mockCandidates}
            searched={searched}
            activeCandidate={activeCandidate}
            activeTab={activeTab}
            onSearch={onSearch}
            onOpenDetail={onOpenCandidateDetail}
            onBackToSearch={onBackToSearch}
            onSelectCandidate={(candidate) => onSelectCandidate(product, candidate)}
          />
        </main>
      </div>
    </Drawer>
  );
}
