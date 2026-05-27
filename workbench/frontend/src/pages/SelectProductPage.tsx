import { PauseCircleOutlined, PlayCircleOutlined, RocketOutlined } from '@ant-design/icons';
import {
  Button,
  Card,
  Form,
  Layout,
  Modal,
  Select,
  Space,
  Statistic,
  TreeSelect,
  Typography,
  message,
} from 'antd';
import { useCallback, useEffect, useMemo, useState } from 'react';
import type { Key } from 'react';
import {
  addProductsToValidationQueue,
  deleteProduct as deleteBackendProduct,
  fetchRpaControlState,
  fetchProductCategories,
  fetchProductStats,
  fetchProducts,
  mapBackendProduct,
  fetchTemuAnalysisState,
  startTemuAnalysis,
  updateRpaControlState,
  uploadImportFile,
} from '../api/backendApi';
import type {
  ProductCategoryOption,
  ProductStats,
  RpaControlState,
  RpaControlStatus,
  TemuAnalysisState,
} from '../api/backendApi';
import { DataImportModal } from '../components/DataImportModal';
import { ProductDetailDrawer } from '../components/ProductDetailDrawer';
import { ProductTable, getPotentialScore } from '../components/ProductTable';
import { mockProducts } from '../mock/products';
import type { ImportSource, Product, SourcingCandidate } from '../types/product';

const { Header, Content } = Layout;
const { Title, Text } = Typography;

type PotentialFilter = 'all' | '80+' | '60-79' | '<60';

type Filters = {
  category?: string;
  potential?: PotentialFilter;
};

const ALL_CATEGORY_VALUE = 'all-categories';

const defaultFilters: Filters = {
  category: ALL_CATEGORY_VALUE,
  potential: 'all',
};

const defaultStats: ProductStats = {
  active_count: mockProducts.filter((product) => product.status !== 'deleted').length,
  recent_7_count: mockProducts.filter((product) => product.status === 'sourced').length,
  recent_30_count: mockProducts.filter((product) => product.status === 'active').length,
  deleted_count: mockProducts.filter((product) => product.status === 'deleted').length,
};

function filterByPotential(product: Product, filter?: PotentialFilter) {
  const score = getPotentialScore(product);
  if (!filter || filter === 'all') return true;
  if (filter === '80+') return score >= 80;
  if (filter === '60-79') return score >= 60 && score < 80;
  return score < 60;
}

function filterByCategory(product: Product, category?: string) {
  if (!category || category === ALL_CATEGORY_VALUE) return true;
  return (
    product.category === category ||
    product.categoryLevel1 === category ||
    product.categoryLevel2 === category ||
    product.categoryPath === category
  );
}

function countRecommended(products: Product[]) {
  return products.filter((product) => getPotentialScore(product) >= 80).length;
}

function countCautious(products: Product[]) {
  return products.filter((product) => {
    const score = getPotentialScore(product);
    return score >= 60 && score < 80;
  }).length;
}

export function SelectProductPage() {
  const [form] = Form.useForm<Filters>();
  const [products, setProducts] = useState<Product[]>(mockProducts);
  const [productTotal, setProductTotal] = useState(mockProducts.length);
  const [productStats, setProductStats] = useState<ProductStats>(defaultStats);
  const [categoryOptions, setCategoryOptions] = useState<ProductCategoryOption[]>([]);
  const [backendReady, setBackendReady] = useState(false);
  const [loadingProducts, setLoadingProducts] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);
  const [filters, setFilters] = useState<Filters>(defaultFilters);
  const [importOpen, setImportOpen] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [activeProduct, setActiveProduct] = useState<Product | undefined>();
  const [sourcingSearched, setSourcingSearched] = useState(false);
  const [activeCandidate, setActiveCandidate] = useState<SourcingCandidate | undefined>();
  const [activeTab, setActiveTab] = useState<'search' | 'detail'>('search');
  const [rpaControl, setRpaControl] = useState<RpaControlState>({
    status: 'running',
    source: 'frontend',
    updated_at: '',
  });
  const [rpaControlLoading, setRpaControlLoading] = useState(false);
  const [temuAnalysis, setTemuAnalysis] = useState<TemuAnalysisState>({ status: 'idle' });
  const [temuAnalysisLoading, setTemuAnalysisLoading] = useState(false);
  const [handledPausePromptAt, setHandledPausePromptAt] = useState<string>('');

  const visibleProducts = useMemo(
    () =>
      products
        .filter((product) => filterByCategory(product, filters.category))
        .filter((product) => filterByPotential(product, filters.potential)),
    [filters.category, filters.potential, products],
  );

  const loadProducts = useCallback(
    async (nextPage = currentPage, nextPageSize = pageSize, nextFilters = filters) => {
      setLoadingProducts(true);
      try {
        const response = await fetchProducts({
          page: nextPage,
          pageSize: nextPageSize,
          category: nextFilters.category === ALL_CATEGORY_VALUE ? undefined : nextFilters.category,
          potential: nextFilters.potential,
        });
        setProducts(response.items.map(mapBackendProduct));
        setProductTotal(response.total);
        setBackendReady(true);
      } catch {
        setBackendReady(false);
        const fallbackProducts = mockProducts.filter((product) => filterByCategory(product, nextFilters.category));
        setProducts(fallbackProducts.slice((nextPage - 1) * nextPageSize, nextPage * nextPageSize));
        setProductTotal(fallbackProducts.length);
      } finally {
        setLoadingProducts(false);
      }
    },
    [currentPage, filters, pageSize],
  );

  const loadStats = useCallback(async () => {
    try {
      const stats = await fetchProductStats();
      setProductStats(stats);
      setBackendReady(true);
    } catch {
      setProductStats(defaultStats);
    }
  }, []);

  const loadCategories = useCallback(async () => {
    try {
      const options = await fetchProductCategories();
      setCategoryOptions(options);
    } catch {
      setCategoryOptions([]);
    }
  }, []);

  const loadRpaControl = useCallback(async () => {
    try {
      const state = await fetchRpaControlState();
      setRpaControl(state);
    } catch {
      setRpaControl((current) => ({ ...current, status: 'running' }));
    }
  }, []);

  const loadTemuAnalysis = useCallback(async () => {
    try {
      const state = await fetchTemuAnalysisState();
      setTemuAnalysis(state);
      if (state.status === 'finished') {
        void loadProducts(currentPage, pageSize, filters);
        void loadStats();
      }
    } catch {
      setTemuAnalysis({ status: 'idle' });
    }
  }, [currentPage, filters, loadProducts, loadStats, pageSize]);

  const setRpaStatus = useCallback(async (status: RpaControlStatus, source = 'frontend') => {
    setRpaControlLoading(true);
    try {
      const state = await updateRpaControlState(status, source);
      setRpaControl(state);
      message.success(status === 'paused' ? 'Temu 分析已暂停' : 'Temu 分析已继续');
    } catch (error) {
      message.error(error instanceof Error ? error.message : 'Temu 分析暂停状态切换失败');
    } finally {
      setRpaControlLoading(false);
    }
  }, []);

  const startTemuFrontendAnalysis = useCallback(async () => {
    setTemuAnalysisLoading(true);
    try {
      const state = await startTemuAnalysis();
      setTemuAnalysis(state);
      await loadRpaControl();
      message.success('Temu 前端分析已启动，请保持 Chrome 和 Temu 页面打开');
    } catch (error) {
      message.error(error instanceof Error ? error.message : 'Temu 前端分析启动失败');
    } finally {
      setTemuAnalysisLoading(false);
    }
  }, [loadRpaControl]);

  useEffect(() => {
    void loadProducts(1, pageSize, filters);
    void loadStats();
    void loadCategories();
    void loadRpaControl();
    void loadTemuAnalysis();
    setCurrentPage(1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (temuAnalysis.status !== 'running') return undefined;
    const timer = window.setInterval(() => {
      void loadTemuAnalysis();
      void loadRpaControl();
    }, 5000);
    return () => window.clearInterval(timer);
  }, [loadRpaControl, loadTemuAnalysis, temuAnalysis.status]);

  const isTemuAnalysisRunning = temuAnalysis.status === 'running';
  const rpaPaused = rpaControl.status === 'paused';
  const temuAnalysisPaused = isTemuAnalysisRunning && rpaPaused;
  const toggleRpaStatus = useCallback(() => {
    if (!isTemuAnalysisRunning) {
      message.warning('Temu 分析未运行，暂无需要暂停的任务');
      return;
    }
    void setRpaStatus(temuAnalysisPaused ? 'running' : 'paused', 'frontend-temu-analysis-toggle');
  }, [isTemuAnalysisRunning, setRpaStatus, temuAnalysisPaused]);

  useEffect(() => {
    if (!isTemuAnalysisRunning) return;
    if (rpaControl.pause_prompt !== 'human_mouse_move') return;
    const promptAt = rpaControl.pause_prompt_at || rpaControl.updated_at || 'unknown';
    if (handledPausePromptAt === promptAt) return;
    setHandledPausePromptAt(promptAt);
    Modal.confirm({
      title: '检测到人工移动鼠标',
      content: `Temu 分析运行中检测到鼠标被人工移动 ${rpaControl.human_mouse_move_count || 2} 次，是否暂停当前分析？`,
      okText: '暂停分析',
      cancelText: '继续运行',
      onOk: () => setRpaStatus('paused', 'frontend-human-mouse-confirm'),
      onCancel: () => setRpaStatus('running', 'frontend-human-mouse-continue'),
    });
  }, [handledPausePromptAt, isTemuAnalysisRunning, rpaControl, setRpaStatus]);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (!(event.ctrlKey && event.shiftKey && event.key.toLowerCase() === 'r')) return;
      event.preventDefault();
      if (!isTemuAnalysisRunning) return;
      toggleRpaStatus();
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isTemuAnalysisRunning, toggleRpaStatus]);

  const verifiedCount = productStats.verified_count ?? products.filter((product) => product.status === 'sourced').length;
  const pendingCount = productStats.pending_count ?? Math.max(0, productStats.active_count - verifiedCount);
  const recommendedCount = productStats.recommended_count ?? countRecommended(products);
  const cautiousCount = productStats.cautious_count ?? countCautious(products);

  const openProduct = (product: Product) => {
    setActiveProduct(product);
    setSourcingSearched(product.status === 'sourced');
    setActiveCandidate(undefined);
    setActiveTab('search');
    setDrawerOpen(true);
  };

  const deleteProduct = (product: Product) => {
    const applyLocalDelete = () => {
      setProducts((current) =>
        current.map((item) => (item.id === product.id ? { ...item, status: 'deleted' } : item)),
      );
      setSelectedRowKeys((keys) => keys.filter((key) => key !== product.id));
      if (activeProduct?.id === product.id) setDrawerOpen(false);
      message.success('商品已移出候选池');
    };

    if (!backendReady) {
      applyLocalDelete();
      return;
    }

    deleteBackendProduct(product.id)
      .then(() => loadProducts(currentPage, pageSize, filters))
      .then(() => loadStats())
      .then(() => {
        if (activeProduct?.id === product.id) setDrawerOpen(false);
        message.success('商品已移出候选池');
      })
      .catch((error) => message.error(error.message || '移出失败'));
  };

  const selectCandidate = (product: Product, candidate: SourcingCandidate) => {
    setProducts((current) =>
      current.map((item) => (item.id === product.id ? { ...item, status: 'sourced' } : item)),
    );
    setActiveProduct({ ...product, status: 'sourced' });
    setActiveCandidate(candidate);
    message.success('已标记为已验证商品');
  };

  const applyFilters = (values: Filters) => {
    const nextFilters = {
      category: values.category || ALL_CATEGORY_VALUE,
      potential: values.potential || 'all',
    };
    setFilters(nextFilters);
    setCurrentPage(1);
    void loadProducts(1, pageSize, nextFilters);
  };

  const addSelectedToValidationQueue = async () => {
    const productIds = selectedRowKeys.map(String);
    if (!productIds.length) return;

    try {
      const result = await addProductsToValidationQueue(productIds);
      message.success(`已加入验证队列：${result.queued_count} 条`);
      setSelectedRowKeys([]);
      await loadStats();
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加入验证队列失败');
    }
  };

  const resetFilters = () => {
    form.setFieldsValue(defaultFilters);
    setFilters(defaultFilters);
    setCurrentPage(1);
    void loadProducts(1, pageSize, defaultFilters);
  };

  const categoryTreeData = [
    { value: ALL_CATEGORY_VALUE, title: '全部类目' },
    ...categoryOptions.map((option) => ({
      value: option.value,
      title: `${option.label} (${option.count})`,
      children: option.children?.map((child) => ({
        value: child.value,
        title: `${child.label} (${child.count})`,
      })),
    })),
  ];

  return (
    <Layout className="selection-layout">
      <Header className="selection-header">
        <div className="selection-header-inner">
          <div className="selection-brand-mark">选</div>
          <div>
            <div className="selection-brand-title">选品</div>
            <div className="selection-brand-subtitle">Temu opportunity workbench</div>
          </div>
          <Space className="selection-header-actions">
            <Button
              className="toolbar-button"
              icon={<RocketOutlined />}
              loading={temuAnalysisLoading || temuAnalysis.status === 'running'}
              onClick={startTemuFrontendAnalysis}
              type="primary"
            >
              {temuAnalysis.status === 'running' ? '分析运行中' : '开始 Temu 分析'}
            </Button>
            <Button
              className={`rpa-control-button ${temuAnalysisPaused ? 'rpa-control-paused' : 'rpa-control-running'}`}
              disabled={!isTemuAnalysisRunning}
              icon={temuAnalysisPaused ? <PlayCircleOutlined /> : <PauseCircleOutlined />}
              loading={rpaControlLoading}
              onClick={toggleRpaStatus}
              title="Temu 分析暂停/继续，快捷键 Ctrl + Shift + R"
            >
              {temuAnalysisPaused ? '继续 Temu 分析' : '暂停 Temu 分析'}
              <span className="rpa-shortcut">Ctrl Shift R</span>
            </Button>
            <Button className="toolbar-button" type="primary" onClick={() => setImportOpen(true)}>
              导入候选商品
            </Button>
            <Button className="toolbar-button" onClick={() => setExportOpen(true)}>
              导出结果
            </Button>
          </Space>
        </div>
      </Header>

      <Content className="selection-content">
        <section className="selection-shell">
          <div className="selection-title-row">
            <div>
              <Title level={2}>选品找货 - 爆品筛选商品池</Title>
              <Text type="secondary">从 1688 候选池进入 Temu 验证队列，优先处理高潜力且竞争不拥挤的商品。</Text>
            </div>
            <div className="rule-chip">强同款阈值 &gt;= 0.90 进入风险复核</div>
          </div>

          <div className="selection-stats-grid">
            <Card className="selection-metric selection-metric-blue">
              <Statistic title="候选商品总数" value={productTotal} />
              <span className="metric-note">{backendReady ? '已连接后端' : '演示数据'}</span>
            </Card>
            <Card className="selection-metric selection-metric-green">
              <Statistic title="已验证" value={verifiedCount} />
              <span className="metric-note">进入复核池</span>
            </Card>
            <Card className="selection-metric selection-metric-amber">
              <Statistic title="待验证" value={pendingCount} />
              <span className="metric-note">等待 Temu 搜索</span>
            </Card>
            <Card className="selection-metric selection-metric-violet">
              <Statistic title="推荐上架" value={recommendedCount} />
              <span className="metric-note">潜力 80+</span>
            </Card>
            <Card className="selection-metric selection-metric-red">
              <Statistic title="谨慎上架" value={cautiousCount} />
              <span className="metric-note">潜力 60-79</span>
            </Card>
          </div>

          <Card className="selection-filter-card">
            <Form form={form} layout="inline" onFinish={applyFilters} initialValues={defaultFilters}>
              <Form.Item label="类目" name="category">
                <TreeSelect
                  dropdownStyle={{ maxHeight: 420, minWidth: 360, overflow: 'auto' }}
                  showSearch
                  style={{ width: 230 }}
                  treeDefaultExpandAll={false}
                  treeNodeFilterProp="title"
                  treeData={categoryTreeData}
                />
              </Form.Item>
              <Form.Item label="潜力指数" name="potential">
                <Select
                  style={{ width: 170 }}
                  options={[
                    { value: 'all', label: '全部' },
                    { value: '80+', label: '80+' },
                    { value: '60-79', label: '60-79' },
                    { value: '<60', label: '<60' },
                  ]}
                />
              </Form.Item>
              <Form.Item className="filter-actions">
                <Space>
                  <Button htmlType="submit" type="primary">
                    筛选
                  </Button>
                  <Button onClick={resetFilters}>重置</Button>
                </Space>
              </Form.Item>
            </Form>
          </Card>

          <Card
            className="selection-table-card"
            title={
              <Space size={12}>
                <span>候选商品池</span>
                <Text type="secondary">已选择 {selectedRowKeys.length} 条</Text>
                <Text type="secondary">按潜力指数、验证状态和竞争强度排序</Text>
              </Space>
            }
            extra={
              <Space>
                <span className="selected-chip">当前显示 {visibleProducts.length} 条</span>
                <Button type="primary" disabled={!selectedRowKeys.length} onClick={addSelectedToValidationQueue}>
                  加入验证队列
                </Button>
              </Space>
            }
          >
            <ProductTable
              products={visibleProducts}
              total={visibleProducts.length}
              currentPage={currentPage}
              pageSize={pageSize}
              selectedRowKeys={selectedRowKeys}
              onSelectedRowKeysChange={setSelectedRowKeys}
              onPageChange={(page, nextPageSize) => {
                setCurrentPage(page);
                setPageSize(nextPageSize);
                void loadProducts(page, nextPageSize, filters);
              }}
              onView={openProduct}
              onDelete={deleteProduct}
              loading={loadingProducts}
            />
          </Card>
        </section>
      </Content>

      <DataImportModal
        open={importOpen}
        onClose={() => setImportOpen(false)}
        onImport={async (file, source: ImportSource) => {
          const result = await uploadImportFile(file, source === '1688' ? '1688' : 'yunqi');
          setImportOpen(false);
          message.success(`导入完成：${result.imported_count} 条商品`);
          setCurrentPage(1);
          await Promise.all([loadProducts(1, pageSize, filters), loadStats(), loadCategories()]);
        }}
      />

      <ProductDetailDrawer
        open={drawerOpen}
        product={activeProduct}
        searched={sourcingSearched}
        activeCandidate={activeCandidate}
        activeTab={activeTab}
        onClose={() => setDrawerOpen(false)}
        onSearch={() => {
          setSourcingSearched(true);
          setActiveTab('search');
        }}
        onOpenCandidateDetail={(candidate) => {
          setActiveCandidate(candidate);
          setActiveTab('detail');
        }}
        onBackToSearch={() => setActiveTab('search')}
        onSelectCandidate={selectCandidate}
      />

      <Modal
        title="导出结果"
        open={exportOpen}
        onCancel={() => setExportOpen(false)}
        onOk={() => {
          setExportOpen(false);
          message.success('已生成当前候选池导出结果');
        }}
        okText="开始导出"
        cancelText="取消"
      >
        <Space direction="vertical" size={16} className="export-modal-content">
          <Text type="secondary">导出当前筛选下的候选商品池，后续会接入 Temu 验证结果与推荐原因。</Text>
          <Card size="small" title="导出范围">
            <Space direction="vertical">
              <Text strong>已勾选商品：{selectedRowKeys.length} 条</Text>
              <Text>当前显示结果：{visibleProducts.length} 条</Text>
              <Text>候选商品总数：{productTotal} 条</Text>
            </Space>
          </Card>
        </Space>
      </Modal>
    </Layout>
  );
}
