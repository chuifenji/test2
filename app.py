import streamlit as st
import json
import pandas as pd
from datetime import datetime
import io

# 初始化全局日志状态
if 'logs' not in st.session_state:
    st.session_state.logs = []


def add_log(message):
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    st.session_state.logs.append(f"[{current_time}] {message}")


# 页面配置
st.set_page_config(page_title="赛题二评测系统", page_icon="🚨", layout="wide")
st.title("🚨 赛题二：敏感舆情和突发事件信息抽取评测平台")
st.markdown("""
**评测规范说明：**
* 采用集合匹配模式，JSON 中的 `answer`（或 `entities`）字段应为字符串列表格式（如：`["事件类型:交通事故", "伤亡人数:2人"]`）。
* 评分权重：精确率 0.4，召回率 0.3，F1值 0.3。综合得分满分为 5.0 分。
""")

# 文件上传区
col1, col2 = st.columns(2)
with col1:
    truth_file = st.file_uploader("上传标准答案 JSON (Ground Truth)", type="json")
with col2:
    pred_file = st.file_uploader("上传预测结果 JSON (Prediction)", type="json")

# 评测逻辑
if st.button("开始评测 (Task 2)", type="primary"):
    if truth_file is None or pred_file is None:
        st.error("请先上传标准答案和预测结果文件！")
        add_log("错误：未完全上传 JSON 文件。")
    else:
        try:
            add_log("📂 开始读取赛题二上传文件...")
            truth_data = json.load(truth_file)
            pred_data = json.load(pred_file)

            truth_results = truth_data.get("results", [])
            pred_results = pred_data.get("results", [])

            if not truth_results or not pred_results:
                st.error("JSON 格式错误：未找到 'results' 字段！")
                add_log("错误：解析失败，缺失 results 列表。")
            else:
                # 构建字典映射，键为 sampleId，值为包含实体的 set（集合）
                # 兼容 answer 或 entities 字段名
                def extract_entities(item):
                    ent = item.get("answer", item.get("entities", []))
                    if isinstance(ent, str):  # 如果错传成了单字符串，强转为列表
                        return set([ent])
                    return set(ent)


                truth_dict = {str(item.get("sampleld", item.get("sampleId"))).strip(): extract_entities(item) for item
                              in truth_results}
                pred_dict = {str(item.get("sampleld", item.get("sampleId"))).strip(): extract_entities(item) for item in
                             pred_results}

                total_true_entities = 0  # 评测集信息总数 (分母 - 召回率)
                total_pred_entities = 0  # 作品抽取信息总数 (分母 - 精确率)
                total_correct_entities = 0  # 正确抽取信息数 (分子)

                error_details = []

                # 开始逐条比对
                for sample_id, true_set in truth_dict.items():
                    pred_set = pred_dict.get(sample_id, set())

                    total_true_entities += len(true_set)
                    total_pred_entities += len(pred_set)

                    # 交集即为正确抽取的信息
                    correct_set = true_set.intersection(pred_set)
                    total_correct_entities += len(correct_set)

                    # 计算错误明细 (差集)
                    missing_entities = true_set - pred_set  # 漏报：答案有但没抽出来
                    extra_entities = pred_set - true_set  # 误报：抽出来了但答案没有

                    if missing_entities or extra_entities:
                        error_details.append({
                            "样本 ID": sample_id,
                            "漏报信息 (影响召回率)": "\n".join(list(missing_entities)) if missing_entities else "无",
                            "误报信息 (影响精确率)": "\n".join(list(extra_entities)) if extra_entities else "无"
                        })

                # 计算三大指标
                precision = total_correct_entities / total_pred_entities if total_pred_entities > 0 else 0
                recall = total_correct_entities / total_true_entities if total_true_entities > 0 else 0
                f1_score = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0

                # 计算 5 分制综合得分 (按赛题权重 0.4, 0.3, 0.3)
                weighted_score = (0.4 * precision) + (0.3 * recall) + (0.3 * f1_score)
                final_score = weighted_score * 5

                # 记录日志
                log_summary = f"📊 [赛题二] 指标 -> 精确率(P): {precision:.2%} | 召回率(R): {recall:.2%} | F1值: {f1_score:.2%} | 综合得分: {final_score:.2f}/5.0"
                add_log(log_summary)

                # 渲染结果面板
                st.divider()
                st.subheader("🎯 评测指标结果")
                m_col1, m_col2, m_col3, m_col4 = st.columns(4)
                m_col1.metric("精确率 (Precision)", f"{precision:.2%}")
                m_col2.metric("召回率 (Recall)", f"{recall:.2%}")
                m_col3.metric("F1 值 (F1-Score)", f"{f1_score:.2%}")
                m_col4.metric("🌟 综合最终得分", f"{final_score:.2f} / 5.0")

                # 错题处理板块
                st.divider()
                st.subheader("❌ 抽取错误明细 (错漏报分析)")
                if error_details:
                    df_errors = pd.DataFrame(error_details)
                    st.write("以下为模型抽取偏差数据，供优化实体边界与事件类型判定参考：")
                    st.dataframe(df_errors, use_container_width=True)

                    # 内存中生成 Excel
                    buffer = io.BytesIO()
                    with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                        df_errors.to_excel(writer, index=False, sheet_name='信息抽取错题分析')

                    current_date = datetime.now().strftime("%m%d_%H%M")
                    st.download_button(
                        label="📥 下载本次错题集 (Excel 格式)",
                        data=buffer.getvalue(),
                        file_name=f"赛题2_错题分析_{current_date}_得分_{final_score:.2f}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    )
                else:
                    st.success("🎉 完美！所有实体抽取完全正确，综合得分：5.0分！未生成错题集。")

        except Exception as e:
            st.error(f"解析过程中发生错误：{str(e)}")
            add_log(f"💥 系统异常：{str(e)}")

# 日志展示区
st.divider()
st.subheader("📝 历史运行日志 (赛题二)")
log_text = "\n".join(reversed(st.session_state.logs))
st.text_area("Logs", value=log_text, height=250, disabled=True, label_visibility="collapsed")