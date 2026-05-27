import { Button, Card, Empty, Image, Input, Space, Tabs, Tag, Typography, message } from 'antd';
import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  fetchCaptured1688Candidates,
  setActive1688CaptureSession,
} from '../api/backendApi';
import type { Captured1688Candidate, Captured1688Sku } from '../api/backendApi';
import type { Product, SourcingCandidate } from '../types/product';

const { Text } = Typography;

type Props = {
  product: Product;
  candidates: SourcingCandidate[];
  searched: boolean;
  activeCandidate?: SourcingCandidate;
  activeTab: 'search' | 'detail';
  onSearch: () => void;
  onOpenDetail: (candidate: SourcingCandidate) => void;
  onBackToSearch: () => void;
  onSelectCandidate: (candidate: SourcingCandidate) => void;
};

function buildKeyword(product: Product) {
  return (product.title || product.titleEn || '')
    .replace(/家用|便携|批发款/g, '')
    .split(/\s+/)
    .slice(0, 8)
    .join(' ');
}

function formatPrice(candidate: Captured1688Candidate) {
  if (candidate.price_range) return candidate.price_range;
  if (candidate.price !== null && candidate.price !== undefined) return `¥${candidate.price.toFixed(2)}`;
  return '待采集';
}

function rawNumber(candidate: Captured1688Candidate, key: string) {
  const value = candidate.raw_data?.[key];
  const number = Number(value);
  return Number.isFinite(number) ? number : undefined;
}

function formatMoneyValue(value?: number) {
  return value === undefined ? '-' : `¥${value.toFixed(2)}`;
}

function formatWeightValue(value?: number) {
  return value === undefined || value <= 0 ? '-' : `${value} kg`;
}

function formatSkuPrice(sku: Captured1688Sku) {
  return sku.price !== undefined && sku.price !== null ? `¥${Number(sku.price).toFixed(2)}` : undefined;
}

function formatSkuStock(sku: Captured1688Sku) {
  return sku.stock !== undefined && sku.stock !== null ? `库存 ${sku.stock}` : undefined;
}

function formatSkuWeight(sku: Captured1688Sku, candidate: Captured1688Candidate) {
  const skuWeight = Number(sku.weight_kg);
  if (Number.isFinite(skuWeight) && skuWeight > 0) return `${skuWeight} kg`;
  const candidateWeight = rawNumber(candidate, 'weight_kg');
  return candidateWeight !== undefined && candidateWeight > 0 ? `${candidateWeight} kg` : undefined;
}

function toStringArray(value: unknown) {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string' && item.trim().length > 0) : [];
}

function uniqueStrings(values: Array<string | null | undefined>) {
  return values.reduce<string[]>((items, value) => {
    if (!value || items.includes(value)) return items;
    return [...items, value];
  }, []);
}

function getCandidateImageUrls(candidate: Captured1688Candidate) {
  const rawGallery = toStringArray(candidate.raw_data?.gallery_image_urls);
  const topLevelGallery = toStringArray(candidate.gallery_image_urls);
  const skuImages = (candidate.sku_list || []).map((sku) => sku.image_url);

  return uniqueStrings([candidate.main_image_url, ...topLevelGallery, ...rawGallery, ...skuImages]);
}

function getSkuImageUrl(_candidate: Captured1688Candidate, sku: Captured1688Sku, _index: number) {
  return sku.image_url || undefined;
}

function getDominantSkuPropName(skuList: Captured1688Sku[]) {
  const counts = new Map<string, number>();
  skuList.forEach((sku) => {
    Object.keys(sku.specs || {}).forEach((key) => {
      if (key !== '规格') counts.set(key, (counts.get(key) || 0) + 1);
    });
  });
  return Array.from(counts.entries()).sort((a, b) => b[1] - a[1])[0]?.[0];
}

function getNormalizedSkuSpecs(sku: Captured1688Sku, dominantPropName?: string) {
  const specs = { ...(sku.specs || {}) };
  if (dominantPropName && specs['规格'] && !specs[dominantPropName]) {
    specs[dominantPropName] = specs['规格'];
    delete specs['规格'];
  }
  return specs;
}

function getSkuSpecText(sku: Captured1688Sku, index: number, dominantPropName?: string) {
  const specs = Object.entries(getNormalizedSkuSpecs(sku, dominantPropName))
    .map(([key, value]) => `${key}: ${value}`)
    .join(' / ');
  return specs || `SKU ${index + 1}`;
}

function getDisplaySkuList(candidate: Captured1688Candidate) {
  const skuList = candidate.sku_list || [];
  const strongSkus = skuList.filter(
    (sku) =>
      sku.price !== undefined ||
      sku.stock !== undefined ||
      (sku.sku_id && !sku.sku_id.startsWith('text-')) ||
      Object.keys(sku.specs || {}).length > 0,
  );
  return strongSkus.length > 0 ? strongSkus : skuList.slice(0, 30);
}

export function Sourcing1688Panel({ product, onSearch }: Props) {
  const [captureStarted, setCaptureStarted] = useState(false);
  const [loadingCandidates, setLoadingCandidates] = useState(false);
  const [capturedCandidates, setCapturedCandidates] = useState<Captured1688Candidate[]>([]);
  const [selectedCandidate, setSelectedCandidate] = useState<Captured1688Candidate | undefined>();
  const [tab, setTab] = useState<'search' | 'detail'>('search');

  const keyword = useMemo(() => buildKeyword(product), [product]);

  const loadCapturedCandidates = useCallback(async () => {
    setLoadingCandidates(true);
    try {
      const items = await fetchCaptured1688Candidates(product.id);
      setCapturedCandidates(items);
      if (!selectedCandidate && items.length > 0) {
        setSelectedCandidate(items[0]);
      }
    } catch {
      setCapturedCandidates([]);
    } finally {
      setLoadingCandidates(false);
    }
  }, [product.id, selectedCandidate]);

  const bindCaptureSession = useCallback(
    async ({ showMessage = false }: { showMessage?: boolean } = {}) => {
      try {
        await setActive1688CaptureSession(product.id);
        setCaptureStarted(true);
        onSearch();
        if (showMessage) {
          message.success('已绑定当前商品，插件采集会回显到这里');
        }
      } catch (error) {
        setCaptureStarted(false);
        if (showMessage) {
          message.error(error instanceof Error ? error.message : '绑定采集商品失败');
        }
      }
    },
    [onSearch, product.id],
  );

  useEffect(() => {
    setCaptureStarted(false);
    setCapturedCandidates([]);
    setSelectedCandidate(undefined);
    setTab('search');
    void loadCapturedCandidates();
    void bindCaptureSession();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [product.id]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      void loadCapturedCandidates();
    }, 3000);
    return () => window.clearInterval(timer);
  }, [loadCapturedCandidates]);

  const startCapture = async () => {
    await bindCaptureSession({ showMessage: true });
    void loadCapturedCandidates();
  };

  const open1688 = () => {
    window.open('https://www.1688.com/', '_blank', 'noopener,noreferrer');
  };

  const selectedCandidateMainImageUrl = selectedCandidate ? getCandidateImageUrls(selectedCandidate)[0] : undefined;

  return (
    <div className="sourcing-panel">
      <Tabs
        activeKey={tab}
        items={[
          { key: 'search', label: '1688 采集' },
          { key: 'detail', label: '采集详情', disabled: !selectedCandidate },
        ]}
        onChange={(key) => setTab(key as 'search' | 'detail')}
      />

      {tab === 'search' ? (
        <div className="sourcing-search">
          <div className="search-row">
            <Input value={keyword} readOnly />
            <Button onClick={open1688}>打开 1688</Button>
            <Button type="primary" onClick={startCapture}>
              开始采集
            </Button>
          </div>

          <Card className="capture-guide" size="small">
            <Space direction="vertical" size={6}>
              <Text strong>采集流程</Text>
              <Text type="secondary">1. 点击开始采集，绑定当前 Temu 商品。</Text>
              <Text type="secondary">2. 使用 1688 官方图搜插件找到同款并进入商品详情页。</Text>
              <Text type="secondary">3. 点击我们的 Chrome 插件打开侧边栏，确认预抓到价格、运费和重量。</Text>
              <Text type="secondary">4. 点击“采集到工作台”，本抽屉会自动刷新候选货源。</Text>
            </Space>
          </Card>

          {capturedCandidates.length === 0 ? (
            <Empty
              className="sourcing-empty"
              description={captureStarted ? '当前商品已绑定，等待插件采集当前 1688 商品页。' : '正在绑定当前商品，请稍后再试。'}
            >
              <Space>
                <Button onClick={startCapture} type="primary">
                  {captureStarted ? '重新绑定' : '开始采集'}
                </Button>
                <Button loading={loadingCandidates} onClick={loadCapturedCandidates}>
                  刷新结果
                </Button>
              </Space>
            </Empty>
          ) : (
            <>
              <Space className="tag-row">
                <Tag color="blue">已采集 {capturedCandidates.length} 个货源</Tag>
                {captureStarted ? <Tag color="green">监听中</Tag> : <Tag>未监听</Tag>}
              </Space>
              <div className="captured-candidate-list">
                {capturedCandidates.map((candidate) => (
                  <Card
                    className="captured-candidate-card"
                    hoverable
                    key={candidate.id}
                    onClick={() => {
                      setSelectedCandidate(candidate);
                      setTab('detail');
                    }}
                  >
                    <div className="captured-candidate-layout">
                      <div className="candidate-image candidate-image-real">
                        {getCandidateImageUrls(candidate)[0] ? (
                          <Image
                            alt={candidate.title}
                            height={76}
                            preview={false}
                            referrerPolicy="no-referrer"
                            src={getCandidateImageUrls(candidate)[0]}
                            width={76}
                          />
                        ) : (
                          <span>1688 图</span>
                        )}
                      </div>
                      <div>
                        <div className="candidate-title">{candidate.title}</div>
                        <div className="candidate-meta-line">
                          <Text strong className="price-red">
                            {formatPrice(candidate)}
                          </Text>
                          {rawNumber(candidate, 'unit_price_with_shipping') !== undefined ? (
                            <Tag color="red">含运费 {formatMoneyValue(rawNumber(candidate, 'unit_price_with_shipping'))}</Tag>
                          ) : null}
                          {rawNumber(candidate, 'weight_kg') !== undefined ? (
                            <Tag color="purple">重量 {formatWeightValue(rawNumber(candidate, 'weight_kg'))}</Tag>
                          ) : null}
                          <Tag color="blue">SKU {getDisplaySkuList(candidate).length}</Tag>
                          {candidate.moq ? <Tag color="gold">MOQ {candidate.moq}</Tag> : null}
                        </div>
                        <Text type="secondary">{candidate.shop_name || '店铺待采集'}</Text>
                      </div>
                    </div>
                  </Card>
                ))}
              </div>
            </>
          )}
        </div>
      ) : selectedCandidate ? (
        <div className="candidate-detail-page">
          <div className="detail-gallery">
            <div className="detail-hero-image detail-hero-image-real">
              {selectedCandidateMainImageUrl ? (
                <Image
                  alt={selectedCandidate.title}
                  height="100%"
                  preview={false}
                  referrerPolicy="no-referrer"
                  src={selectedCandidateMainImageUrl}
                  width="100%"
                />
              ) : (
                '1688 商品大图'
              )}
            </div>
          </div>
          <div className="detail-info">
            <Typography.Title level={4}>{selectedCandidate.title}</Typography.Title>
            <Space wrap>
              <Tag color="blue">1688 已采集</Tag>
              <Tag color="green">SKU {getDisplaySkuList(selectedCandidate).length}</Tag>
              {selectedCandidate.offer_id ? <Tag>Offer {selectedCandidate.offer_id}</Tag> : null}
            </Space>
            <div className="detail-metrics">
              <div>
                <Text type="secondary">采购价</Text>
                <strong className="price-large">{formatPrice(selectedCandidate)}</strong>
              </div>
              <div>
                <Text type="secondary">含运费单件</Text>
                <strong>{formatMoneyValue(rawNumber(selectedCandidate, 'unit_price_with_shipping'))}</strong>
              </div>
              <div>
                <Text type="secondary">重量</Text>
                <strong>{formatWeightValue(rawNumber(selectedCandidate, 'weight_kg'))}</strong>
              </div>
              <div>
                <Text type="secondary">运费</Text>
                <strong>{formatMoneyValue(rawNumber(selectedCandidate, 'shipping_fee'))}</strong>
              </div>
              <div>
                <Text type="secondary">MOQ</Text>
                <strong>{selectedCandidate.moq || '-'}</strong>
              </div>
              <div>
                <Text type="secondary">店铺</Text>
                <strong>{selectedCandidate.shop_name || '-'}</strong>
              </div>
              <div>
                <Text type="secondary">采集时间</Text>
                <strong>{selectedCandidate.captured_at.slice(0, 19)}</strong>
              </div>
            </div>
            <div className="detail-lines">
              <p>链接：{selectedCandidate.product_url}</p>
              <p>店铺链接：{selectedCandidate.shop_url || '-'}</p>
            </div>
            <Card
              extra={
                <Text type="secondary">
                  主图 {getCandidateImageUrls(selectedCandidate).length} / SKU 图{' '}
                  {getDisplaySkuList(selectedCandidate).filter((sku) => sku.image_url).length}
                </Text>
              }
              size="small"
              title="SKU 数据"
            >
              {getDisplaySkuList(selectedCandidate).length === 0 ? (
                <Text type="secondary">插件暂未采集到 SKU 明细。</Text>
              ) : (
                <div className="sku-list">
                  {getDisplaySkuList(selectedCandidate).map((sku, index, displaySkuList) => {
                    const dominantPropName = getDominantSkuPropName(displaySkuList);
                    const skuImageUrl = getSkuImageUrl(selectedCandidate, sku, index);
                    return (
                      <div className="sku-row" key={sku.sku_id || index}>
                        <div className="sku-main">
                          <div className="sku-image">
                            {skuImageUrl ? (
                              <Image
                                alt={getSkuSpecText(sku, index, dominantPropName)}
                                height={44}
                                preview
                                referrerPolicy="no-referrer"
                                src={skuImageUrl}
                                width={44}
                              />
                            ) : (
                              <span>SKU</span>
                            )}
                          </div>
                          <div className="sku-text">
                            <Text strong>{getSkuSpecText(sku, index, dominantPropName)}</Text>
                          </div>
                        </div>
                        <div className="sku-meta">
                          {formatSkuPrice(sku) ? (
                            <Text strong className="price-red">
                              {formatSkuPrice(sku)}
                            </Text>
                          ) : null}
                          {formatSkuStock(sku) ? <Text type="secondary">{formatSkuStock(sku)}</Text> : null}
                          {formatSkuWeight(sku, selectedCandidate) ? (
                            <Text type="secondary">重量 {formatSkuWeight(sku, selectedCandidate)}</Text>
                          ) : null}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </Card>
            <Space className="detail-actions">
              <Button onClick={() => setTab('search')}>返回采集列表</Button>
              <Button onClick={() => window.open(selectedCandidate.product_url, '_blank', 'noopener,noreferrer')}>
                打开 1688 原页
              </Button>
              <Button type="primary">确认使用该货源</Button>
            </Space>
          </div>
        </div>
      ) : null}
    </div>
  );
}
