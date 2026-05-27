import { Button, Image, InputNumber, Progress, Space, Table, Tag, Tooltip } from 'antd';
import type { ColumnsType, TableRowSelection } from 'antd/es/table/interface';
import { useEffect, useMemo, useState } from 'react';
import type { Key } from 'react';
import type { Product } from '../types/product';

type Props = {
  products: Product[];
  total: number;
  currentPage: number;
  pageSize: number;
  selectedRowKeys: Key[];
  onSelectedRowKeysChange: (keys: Key[]) => void;
  onPageChange: (page: number, pageSize: number) => void;
  onView: (product: Product) => void;
  onDelete: (product: Product) => void;
  loading?: boolean;
};

function currency(value: number) {
  return `$${value.toFixed(2)}`;
}

function compactMoney(value: number) {
  if (value >= 1000000) return `$${(value / 1000000).toFixed(1)}M`;
  if (value >= 1000) return `$${(value / 1000).toFixed(1)}K`;
  return `$${value.toLocaleString()}`;
}

function clamp(value: number, min: number, max: number) {
  return Math.max(min, Math.min(max, value));
}

export function getPotentialScore(product: Product) {
  if (product.potentialScore !== undefined) return product.potentialScore;
  const salesScore = Math.min(32, Math.log10(product.sales + 1) * 8);
  const gmvScore = Math.min(28, Math.log10(product.gmv + 1) * 6.5);
  const growthScore = Math.min(24, Math.max(0, product.growthRate) / 4);
  const reviewScore = Math.min(10, Math.log10(product.reviewCount + 1) * 2.5);
  const freshnessScore = product.period.includes('7') ? 6 : 3;
  return Math.round(clamp(salesScore + gmvScore + growthScore + reviewScore + freshnessScore, 0, 99));
}

function getPotentialTone(score: number): 'success' | 'warning' | 'default' | 'error' {
  if (score >= 80) return 'success';
  if (score >= 60) return 'warning';
  if (score >= 45) return 'default';
  return 'error';
}

function getSearchKeyword(product: Product) {
  if (product.searchKeyword) return product.searchKeyword;
  const source = product.titleEn || product.title || product.category;
  const normalized = source
    .replace(/[^\p{L}\p{N}\s-]/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim();

  if (!normalized) return product.category || 'temu product';
  const words = normalized.split(' ');
  if (words.length >= 3) return words.slice(0, 5).join(' ').toLowerCase();
  return normalized.toLowerCase();
}

function getValidationLine(product: Product) {
  const analysis = product.competitionAnalysis;
  if (!analysis) return '待 Temu 前端验证';
  const strong = analysis.strongCompetitorCount ?? 0;
  const relevant = analysis.relevantCompetitorCount ?? 0;
  const fullManaged = analysis.fullManagedRelevantCompetitorCount ?? 0;
  const panels = analysis.assistantPanelsCaptured ?? 0;
  return `强竞品 ${strong} / 相关 ${relevant} / 全托 ${fullManaged} / 助手面板 ${panels}`;
}

function ProductThumb({
  alt,
  src,
  tone,
}: {
  alt: string;
  src?: string;
  tone: Product['imageTone'];
}) {
  const [broken, setBroken] = useState(false);

  useEffect(() => {
    setBroken(false);
  }, [src]);

  return (
    <div className={`product-thumb product-thumb-${tone}`}>
      {src && !broken ? (
        <Image
          alt={alt}
          height={46}
          loading="lazy"
          preview={{ mask: '预览' }}
          referrerPolicy="no-referrer"
          src={src}
          width={46}
          onError={() => setBroken(true)}
        />
      ) : (
        <span>图</span>
      )}
    </div>
  );
}

function ProductTitleBlock({
  product,
  onView,
}: {
  product: Product;
  onView: (product: Product) => void;
}) {
  const visibleTitle = product.titleEn || product.title;

  return (
    <div className="product-title-stack">
      <Tooltip
        placement="topLeft"
        title={<div className="product-title-tooltip">{product.title}</div>}
      >
        <button className="product-title-link" type="button" onClick={() => onView(product)}>
          {visibleTitle}
        </button>
      </Tooltip>
      <div className="product-title-tags">
        <Tag color={product.status === 'sourced' ? 'green' : 'blue'}>
          {product.status === 'sourced' ? '已验证' : '待验证'}
        </Tag>
        <Tag color="default">{product.category || '未分类'}</Tag>
        <Tag color={product.competitionAnalysis ? 'purple' : 'default'}>
          {product.competitionAnalysis ? '已前端分析' : '待前端分析'}
        </Tag>
      </div>
    </div>
  );
}

export function ProductTable({
  products,
  total,
  currentPage,
  pageSize,
  selectedRowKeys,
  onSelectedRowKeysChange,
  onPageChange,
  onView,
  loading,
}: Props) {
  const [pageSizeDraft, setPageSizeDraft] = useState<number | null>(10);

  useEffect(() => {
    setPageSizeDraft(pageSize);
  }, [pageSize]);

  const rows = useMemo(
    () => [...products].sort((a, b) => getPotentialScore(b) - getPotentialScore(a)),
    [products],
  );

  const commitPageSize = () => {
    const nextPageSize = pageSizeDraft ?? pageSize;
    const normalizedPageSize = Math.max(1, Math.min(100, Math.floor(nextPageSize)));
    setPageSizeDraft(normalizedPageSize);
    onPageChange(1, normalizedPageSize);
  };

  const rowSelection: TableRowSelection<Product> = {
    columnWidth: 36,
    selectedRowKeys,
    onChange: onSelectedRowKeysChange,
  };

  const columns: ColumnsType<Product> = [
    {
      title: '商品',
      dataIndex: 'title',
      width: '34%',
      render: (_, product) => (
        <div className="product-cell">
          <ProductThumb alt={product.titleEn || product.title} src={product.mainImageUrl} tone={product.imageTone} />
          <ProductTitleBlock product={product} onView={onView} />
        </div>
      ),
    },
    {
      title: '价格',
      dataIndex: 'price',
      width: 96,
      render: currency,
    },
    {
      title: '销量',
      dataIndex: 'sales',
      width: 96,
      render: (value: number) => value.toLocaleString(),
    },
    {
      title: 'GMV',
      dataIndex: 'gmv',
      width: 108,
      render: compactMoney,
    },
    {
      title: '搜索关键词',
      key: 'keyword',
      width: '22%',
      render: (_, product) => (
        <div className="keyword-stack">
          <span className="keyword-cell">{getSearchKeyword(product)}</span>
          <span className="keyword-validation-line">{getValidationLine(product)}</span>
        </div>
      ),
    },
    {
      title: '潜力',
      key: 'potential',
      width: 132,
      render: (_, product) => {
        const score = getPotentialScore(product);
        const tone = getPotentialTone(score);
        return (
          <div className="potential-cell">
            <Tag color={tone}>{score}</Tag>
            <Progress percent={score} showInfo={false} size="small" strokeColor={score >= 80 ? '#059669' : '#f59e0b'} />
          </div>
        );
      },
    },
    {
      title: '操作',
      key: 'action',
      width: 92,
      render: (_, product) => (
        <Button type="primary" size="small" onClick={() => onView(product)}>
          查看
        </Button>
      ),
    },
  ];

  return (
    <Table<Product>
      columns={columns}
      dataSource={rows}
      loading={loading}
      pagination={{
        current: currentPage,
        pageSize,
        total,
        showSizeChanger: false,
        showTotal: (total) => (
          <Space className="page-helper" size={8}>
            <span>共 {total} 条</span>
            <span>每页</span>
            <InputNumber
              aria-label="每页显示商品数"
              className="page-size-input"
              controls={false}
              max={100}
              min={1}
              precision={0}
              size="small"
              value={pageSizeDraft}
              onBlur={commitPageSize}
              onChange={(value) => setPageSizeDraft(value)}
              onPressEnter={commitPageSize}
            />
            <span>条</span>
          </Space>
        ),
        onChange: (page) => onPageChange(page, pageSize),
      }}
      rowKey="id"
      rowSelection={rowSelection}
      size="middle"
      tableLayout="fixed"
    />
  );
}
