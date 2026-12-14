import dataclasses
import os

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
from sentence_transformers import SentenceTransformer
from wordcloud import WordCloud

from src.duplicates import find_duplicate_link, find_similar
from src.enrich import canonical_url, detect_source, enrich
from src.galaxy_3d import prepare_galaxy_payload, render_galaxy_html
from src.recall import (
    DURUM_ARSIV,
    DURUMLAR,
    build_recall_frame,
    ensure_recall_columns,
    pick_for_recall,
    recall_id,
)
from src.search_core import (
    build_embedding_texts,
    clean_tags,
    compute_hybrid_scores,
    extract_words_for_analytics,
    load_stopwords,
    relevance_badge,
    safe_display_url,
)
from src.vector_store import (
    compute_incremental_embeddings,
    make_text_key,
    project_3d_coordinates,
)

# --- SAYFA AYARLARI ---
st.set_page_config(page_title="My Semantic Brain", layout="wide")


# --- 1. MODELİ YÜKLE ---
@st.cache_resource
def load_model():
    # Çok dilli model Türkçe açıklamalarda çok daha iyi sonuç verir.
    # İndirilemezse (ağ/SSL kısıtı) cache'teki İngilizce modele düşülür.
    primary_name = "paraphrase-multilingual-MiniLM-L12-v2"
    fallback_name = "all-MiniLM-L6-v2"
    try:
        return SentenceTransformer(primary_name), primary_name
    except Exception:
        st.warning(
            "⚠️ Çok dilli model indirilemedi; cache'teki all-MiniLM-L6-v2 kullanılıyor "
            "(Türkçe arama kalitesi düşük olabilir)."
        )
        # local_files_only: ağa hiç çıkmadan HF cache'inden yükler (SSL/proxy kısıtlarında da çalışır)
        return SentenceTransformer(fallback_name, local_files_only=True), fallback_name


model, model_name = load_model()


# --- 2. YARDIMCI & ÖNBELLEK FONKSİYONLARI ---
@st.cache_data
def clean_tags_cached(tag_input):
    return clean_tags(tag_input)


def get_unique_tags(dataframe):
    all_tags = set()
    if not dataframe.empty:
        for tags in dataframe["Tags"].fillna("").astype(str):
            splitted = [t.strip() for t in tags.split(",") if t.strip()]
            all_tags.update(splitted)
    return sorted(list(all_tags))


@st.cache_data
def load_stopwords_cached():
    return load_stopwords()


@st.cache_resource
def get_embedding_cache() -> dict:
    return {}


@st.cache_resource
def get_umap_state() -> dict:
    return {}


@st.cache_data
def get_tag_vectors(tags_tuple: tuple[str, ...], active_model_name: str) -> np.ndarray:
    if not tags_tuple:
        return np.empty((0, 0), dtype=np.float32)
    return np.asarray(
        model.encode(list(tags_tuple), normalize_embeddings=True),
        dtype=np.float32,
    )


# --- 3. VERİ YÖNETİMİ ---
DATA_FILE = "data.csv"
# CSV'ye yazılan tek kolon listesi; hesaplanan kolonlar (x, y, z, Benzerlik) asla dosyaya gitmez
COLUMNS = [
    "Baslik",
    "Link",
    "Aciklama",
    "Tags",
    "Kaynak",
    "Gorsel",
    "EklenmeTarihi",
    "SonGosterim",
    "HatirlamaSayisi",
    "Durum",
]
# "Bugün Hatırla" günü kullanıcının saat dilimine göre döner (sunucu UTC olabilir)
APP_TZ = "Europe/Istanbul"


@st.cache_data
def load_data():
    if not os.path.exists(DATA_FILE):
        data = {
            "Baslik": ["ElevenLabs", "Midjourney", "Notion AI", "ChatGPT", "Blender"],
            "Link": [
                "https://elevenlabs.io",
                "https://www.midjourney.com",
                "https://www.notion.so",
                "https://chatgpt.com",
                "https://www.blender.org",
            ],
            "Aciklama": [
                "Yapay zeka ile ses kopyalama ve metinden ses üretme aracı.",
                "Metinden görsel oluşturan yapay zeka sanat aracı.",
                "Not alma uygulaması içinde yapay zeka asistanı.",
                "Sohbet edebilen, kod yazan yapay zeka asistanı.",
                "3 boyutlu modelleme ve animasyon programı.",
            ],
            "Tags": [
                "ai, ses, tool",
                "ai, görsel, sanat",
                "ai, ofis, not",
                "ai, chat, bot",
                "tasarım, 3d, modelleme",
            ],
        }
        pd.DataFrame(data).to_csv(DATA_FILE, index=False)

    raw_df = pd.read_csv(DATA_FILE)
    # Eski 4 kolonlu CSV'ler ve yedekler için eksik kolonları tamamla
    for col in COLUMNS:
        if col not in raw_df.columns:
            raw_df[col] = ""
    extra = ["Link", "Kaynak", "Gorsel", "EklenmeTarihi"]
    raw_df[extra] = raw_df[extra].fillna("").astype(str)
    raw_df["Kaynak"] = [
        k or (detect_source(canonical_url(link)) if canonical_url(link) else "web")
        for k, link in zip(raw_df["Kaynak"], raw_df["Link"])
    ]
    return ensure_recall_columns(raw_df)[COLUMNS].copy()


def _invalidate_data_caches():
    load_data.clear()
    process_embeddings.clear()
    clean_tags_cached.clear()
    get_tag_vectors.clear()
    build_galaxy_html.clear()


df = load_data()


# --- 4. ARTIMLI VEKTÖR & 3D PROJEKSİYON HESAPLAMA ---
@st.cache_data
def process_embeddings(dataframe: pd.DataFrame, force_refit: bool = False):
    work_df = dataframe.copy()
    texts = build_embedding_texts(work_df)
    keys = [make_text_key(model_name, t) for t in texts]

    emb_cache = get_embedding_cache()
    embeddings, stats = compute_incremental_embeddings(
        texts=texts,
        model_name=model_name,
        encode_fn=lambda batch: model.encode(batch, normalize_embeddings=True),
        memory_cache=emb_cache,
    )

    umap_state = get_umap_state()
    coords, _ = project_3d_coordinates(
        embeddings=embeddings,
        keys=keys,
        umap_state=umap_state,
        force_refit=force_refit,
    )

    work_df["x"] = coords[:, 0]
    work_df["y"] = coords[:, 1]
    work_df["z"] = coords[:, 2]
    return work_df, embeddings, stats


if not df.empty:
    force_refit = st.session_state.pop("force_refit_galaxy", False)
    df, embeddings, embed_stats = process_embeddings(df, force_refit=force_refit)
else:
    embeddings = np.empty((0, 0), dtype=np.float32)
    embed_stats = {"total": 0, "cached": 0, "computed": 0}


# --- 5. ÖNBELLEKLİ GÖRSELLEŞTİRME & ANALİZ YARDIMCILARI ---
@st.cache_data
def build_galaxy_html(
    coords_tuple: tuple[tuple[float, float, float], ...],
    titles_tuple: tuple[str, ...],
    descs_tuple: tuple[str, ...],
    links_tuple: tuple[str, ...],
    tags_tuple: tuple[str, ...],
    sources_tuple: tuple[str, ...],
    filtered_embeddings: np.ndarray,
    query_text: str = "",
    query_scores_tuple: tuple[float, ...] | None = None,
) -> str:
    plot_df = pd.DataFrame(
        {
            "x": [c[0] for c in coords_tuple],
            "y": [c[1] for c in coords_tuple],
            "z": [c[2] for c in coords_tuple],
            "Baslik": list(titles_tuple),
            "Aciklama": list(descs_tuple),
            "Link": list(links_tuple),
            "Tags": list(tags_tuple),
            "Kaynak": list(sources_tuple),
        }
    )
    q_scores = (
        np.array(query_scores_tuple, dtype=np.float32)
        if query_scores_tuple is not None
        else None
    )
    payload = prepare_galaxy_payload(
        plot_df,
        filtered_embeddings,
        query_text=query_text,
        query_scores=q_scores,
    )
    return render_galaxy_html(payload)


@st.cache_data
def compute_analytics_data(
    descs_tuple: tuple[str, ...],
    tags_tuple: tuple[str, ...],
    analysis_type: str,
    stopwords_tuple: tuple[str, ...],
):
    temp_df = pd.DataFrame({"Aciklama": list(descs_tuple), "Tags": list(tags_tuple)})
    words_list = extract_words_for_analytics(temp_df, analysis_type, set(stopwords_tuple))
    if not words_list:
        return tuple(), pd.DataFrame(columns=["Kelime", "Frekans"])
    word_counts = pd.Series(words_list).value_counts().reset_index()
    word_counts.columns = ["Kelime", "Frekans"]
    return tuple(words_list), word_counts.head(10)


@st.cache_data
def build_analytics_charts(top_10_df: pd.DataFrame):
    fig_pie = px.pie(
        top_10_df,
        values="Frekans",
        names="Kelime",
        template="plotly_dark",
        hole=0.4,
    )
    fig_pie.update_layout(paper_bgcolor="#0E1117", plot_bgcolor="#0E1117")

    fig_bar = px.bar(
        top_10_df,
        x="Frekans",
        y="Kelime",
        orientation="h",
        template="plotly_dark",
        color="Frekans",
    )
    fig_bar.update_layout(
        yaxis={"categoryorder": "total ascending"},
        paper_bgcolor="#0E1117",
        plot_bgcolor="#0E1117",
    )
    return fig_pie, fig_bar


@st.cache_data
def generate_wordcloud_image(words_tuple: tuple[str, ...]) -> np.ndarray:
    text_for_cloud = " ".join(words_tuple)
    wc = WordCloud(
        width=800,
        height=400,
        background_color="#0E1117",
        colormap="turbo",
        min_font_size=10,
    ).generate(text_for_cloud)
    return wc.to_array()


# --- ARAYÜZ ---
st.title("🧠 My Semantic Brain")


# --- LİNKTEN DOLDURMA & CALLBACK'LER ---
@st.cache_data(ttl=86400, show_spinner=False)
def cached_enrich(url):
    return dataclasses.asdict(enrich(url))  # cache_data için düz dict


def fill_from_link():
    # on_click callback: widget'lar çizilmeden önce çalışır, bu yüzden form alanlarına yazmak güvenli
    url = st.session_state.get("new_link_input", "").strip()
    if not url:
        st.session_state.link_msg = ("warning", "Önce bir link yapıştır.")
        return
    with st.spinner("Link okunuyor..."):
        meta = cached_enrich(url)
    if not meta["ok"]:
        cached_enrich.clear()  # başarısız sonuç önbellekte kalmasın, tekrar denenebilsin
        st.session_state.link_meta = None
        st.session_state.link_msg = (
            "warning",
            f"Bilgi çekilemedi ({meta['error']}). Elle doldurabilirsin.",
        )
        return
    st.session_state.link_meta = meta
    st.session_state.new_link_input = meta["url"]  # takip parametreleri temizlenmiş hali
    # Sadece BOŞ alanları doldur; kullanıcının yazdığını ezme
    if not st.session_state.get("new_title_input"):
        st.session_state.new_title_input = meta["title"]
    if not st.session_state.get("new_desc_input"):
        st.session_state.new_desc_input = meta["description"]
    if meta["tag_candidates"] and not st.session_state.get("new_tags_input"):
        st.session_state.new_tags_input = ", ".join(meta["tag_candidates"])
    st.session_state.link_msg = ("success", f"✅ {meta['source']} kaynağından dolduruldu")


def suggest_tags_callback(existing_tags: list[str]):
    desc = st.session_state.get("new_desc_input", "").strip()
    if not desc:
        st.session_state.tag_msg = ("warning", "Lütfen önce bir açıklama yaz.")
        return
    if not existing_tags:
        st.session_state.tag_msg = ("warning", "Henüz hiç etiket yok.")
        return

    desc_vec = np.asarray(
        model.encode([desc], normalize_embeddings=True),
        dtype=np.float32,
    )
    tags_vec = get_tag_vectors(tuple(existing_tags), model_name)
    sims = np.dot(tags_vec, desc_vec.T).flatten()

    top_indices = np.argsort(sims)[::-1][:5]
    suggested_tags = [existing_tags[i] for i in top_indices if sims[i] > 0.25]

    if suggested_tags:
        result_str = ", ".join(suggested_tags)
        st.session_state.new_tags_input = result_str
        st.session_state.tag_toast = (f"Önerilen Etiketler: {result_str}", "🤖")
    else:
        st.session_state.tag_toast = ("Yeterince benzer bir etiket bulunamadı.", "🤷‍♂️")


def pick_lucky_callback(candidates_df: pd.DataFrame):
    if not candidates_df.empty:
        picked = candidates_df.sample(1).iloc[0]
        st.session_state.lucky_selection = picked
        st.session_state.search_query_input = picked["Baslik"]


def refit_galaxy_callback():
    st.session_state["force_refit_galaxy"] = True
    process_embeddings.clear()


# --- BUGÜN HATIRLA ---
def _today_str() -> str:
    return pd.Timestamp.now(tz=APP_TZ).strftime("%Y-%m-%d")


def _update_record(rid: str, make_updates) -> bool:
    """Kimliği verilen kaydı CSV'de günceller. make_updates(satır) -> {kolon: değer}."""
    rows = load_data()
    ids = [recall_id(b, lk) for b, lk in zip(rows["Baslik"], rows["Link"])]
    if rid not in ids:
        st.session_state.recall_msg = ("warning", "Kayıt bulunamadı; liste yenilendi.")
        return False
    label = rows.index[ids.index(rid)]
    for col, value in make_updates(rows.loc[label]).items():
        rows.loc[label, col] = value
    ensure_recall_columns(rows)[COLUMNS].to_csv(DATA_FILE, index=False)
    _invalidate_data_caches()
    return True


def recall_remembered_callback(rid: str, title: str):
    def updates(row):
        return {"HatirlamaSayisi": int(row["HatirlamaSayisi"]) + 1, "SonGosterim": _today_str()}

    if _update_record(rid, updates):
        st.session_state.recall_msg = ("success", f"✅ {title}: hatırlandı, daha seyrek sorulacak.")


def recall_archive_callback(rid: str, title: str):
    def updates(_row):
        return {"Durum": DURUM_ARSIV, "SonGosterim": _today_str()}

    if _update_record(rid, updates):
        st.session_state.recall_msg = ("info", f"🗄️ {title} arşivlendi. Veri Yönetimi'nden geri alabilirsin.")


def recall_note_callback(rid: str, title: str):
    note_key = f"recall_note_{rid}"
    note = str(st.session_state.get(note_key, "")).strip()
    if not note:
        st.session_state.recall_msg = ("warning", "Önce notu yaz.")
        return

    def updates(row):
        current = str(row["Aciklama"]).strip()
        return {"Aciklama": f"{current} {note}".strip(), "SonGosterim": _today_str()}

    if _update_record(rid, updates):
        st.session_state[note_key] = ""
        st.session_state.recall_msg = ("success", f"✏️ {title}: not açıklamaya eklendi.")


def render_recall_section(data: pd.DataFrame):
    """Liste sekmesinin üstünde günün 3 kaydını ve aksiyonlarını gösterir."""
    if data.empty:
        return
    today = _today_str()
    frame = build_recall_frame(data)
    handled_today = data["SonGosterim"] == today
    remaining = max(0, 3 - int(handled_today.sum()))
    picks = pick_for_recall(
        frame[~handled_today],
        k=remaining,
        now=pd.Timestamp.now(tz="UTC"),
        seed=int(today.replace("-", "")),
    )

    with st.expander("🧠 Bugün Hatırla", expanded=True):
        if st.session_state.get("recall_msg"):
            kind, text = st.session_state.pop("recall_msg")
            getattr(st, kind)(text)
        if picks.empty:
            st.write(
                "Bugünlük hatırlanacak kayıt kalmadı. 🎉"
                if handled_today.any()
                else "Hatırlanacak kayıt yok."
            )
        for idx in picks.index:
            row = data.loc[idx]
            rid = frame.loc[idx, "id"]
            title = str(row["Baslik"])
            desc = str(row["Aciklama"]).strip()
            safe_url = safe_display_url(row["Link"])
            link_md = f" · [aç]({safe_url})" if safe_url else ""
            st.markdown(f"**{title}**{link_md}  \n{desc or '_Açıklama yok_'}")
            if len(desc) < 20:
                st.caption("Bu neydi? Kısa bir not eklersen arama ve galaksi daha iyi eşleştirir.")
            col_ok, col_archive, col_note, col_note_btn = st.columns([1.3, 1.1, 2.4, 1.2])
            with col_ok:
                st.button(
                    "✅ Hatırladım",
                    key=f"recall_ok_{rid}",
                    on_click=recall_remembered_callback,
                    args=(rid, title),
                    width="stretch",
                )
            with col_archive:
                st.button(
                    "🗄️ Arşivle",
                    key=f"recall_archive_{rid}",
                    on_click=recall_archive_callback,
                    args=(rid, title),
                    width="stretch",
                )
            with col_note:
                st.text_input(
                    "Not",
                    key=f"recall_note_{rid}",
                    placeholder="Bu neydi? Kısa not...",
                    label_visibility="collapsed",
                )
            with col_note_btn:
                st.button(
                    "✏️ Not ekle",
                    key=f"recall_note_btn_{rid}",
                    on_click=recall_note_callback,
                    args=(rid, title),
                    width="stretch",
                )
            st.divider()
        if handled_today.any():
            st.caption(f"Bugün {int(handled_today.sum())} kayıt ele alındı.")


# --- SIDEBAR ---
with st.sidebar:
    st.header("🏷️ Filtrele")
    unique_tags_list = get_unique_tags(df)
    selected_tags = st.multiselect(
        "Etiket Seç (Hybrid Search)",
        unique_tags_list,
        placeholder="Tümünü Göster",
    )
    use_and_logic = st.checkbox("Sadece tüm etiketleri içerenleri getir (AND)", value=False)
    show_archived = st.checkbox("🗄️ Arşivdekileri de göster", value=False)

    st.divider()

    st.header("➕ Yeni İçerik Ekle")

    if st.session_state.get("data_saved", False):
        st.session_state.new_title_input = ""
        st.session_state.new_link_input = ""
        st.session_state.new_desc_input = ""
        st.session_state.new_tags_input = ""
        st.session_state.link_meta = None
        st.session_state.pop("similar_warning", None)
        st.session_state.pop("similar_ack", None)
        st.session_state.data_saved = False

    st.text_input(
        "Link",
        key="new_link_input",
        placeholder="YouTube, Instagram, X, TikTok, GitHub, site...",
    )
    st.button("🔗 Linkten Doldur", on_click=fill_from_link, width="stretch")
    if st.session_state.get("link_msg"):
        kind, text = st.session_state.pop("link_msg")
        getattr(st, kind)(text)
    preview = st.session_state.get("link_meta")
    if preview and preview.get("image"):
        st.image(preview["image"], width=160)  # sabit genişlik: dikey (reel/TikTok) görseller formu aşağı itmesin

    new_title = st.text_input("Başlık", key="new_title_input")
    new_desc = st.text_area("Açıklama", key="new_desc_input")
    new_link = st.session_state.get("new_link_input", "")

    if "new_tags_input" not in st.session_state:
        st.session_state.new_tags_input = ""

    st.button("✨ Tag Öner", on_click=suggest_tags_callback, args=(unique_tags_list,))
    if st.session_state.get("tag_msg"):
        kind, text = st.session_state.pop("tag_msg")
        getattr(st, kind)(text)
    if st.session_state.get("tag_toast"):
        toast_msg, toast_icon = st.session_state.pop("tag_toast")
        st.toast(toast_msg, icon=toast_icon)

    raw_tags = st.text_input("Etiketler (ai, ses)", key="new_tags_input")

    # Çok benzer kayıt uyarısı yalnızca aynı başlık/açıklama için geçerli; metin değişince kaybolur
    form_signature = (new_title, new_desc)
    similar_ack = False
    pending_warning = st.session_state.get("similar_warning")
    if pending_warning and pending_warning[0] == form_signature:
        st.warning(pending_warning[1])
        similar_ack = st.checkbox("Benzerine rağmen kaydet", key="similar_ack")

    if st.button("Kaydet"):
        if new_title and new_desc:
            final_tags = clean_tags_cached(raw_tags)
            meta = st.session_state.get("link_meta") or {}
            link = canonical_url(new_link)
            current_rows = load_data()
            dup_pos = find_duplicate_link(current_rows["Link"].tolist(), link) if link else None

            similar = []
            if dup_pos is None and not similar_ack and embeddings.size > 0:
                new_text = build_embedding_texts(
                    pd.DataFrame([{"Baslik": new_title, "Aciklama": new_desc, "Tags": final_tags}])
                )[0]
                new_vec = model.encode([new_text], normalize_embeddings=True)
                similar = find_similar(embeddings, np.asarray(new_vec)[0])

            if dup_pos is not None:
                st.error(
                    f"Bu link zaten kayıtlı: **{current_rows.iloc[dup_pos]['Baslik']}**. "
                    "Değiştirmek için Veri Yönetimi sekmesini kullan."
                )
            elif similar:
                names = ", ".join(f"{df.iloc[i]['Baslik']} ({score:.2f})" for i, score in similar)
                st.session_state.similar_warning = (
                    form_signature,
                    f"Çok benzer kayıt var: {names}. Yine de eklemek için kutuyu işaretleyip tekrar Kaydet'e bas.",
                )
                st.rerun()
            else:
                new_data = pd.DataFrame(
                    [
                        {
                            "Baslik": new_title,
                            "Link": link,
                            "Aciklama": new_desc,
                            "Tags": final_tags,
                            "Kaynak": detect_source(link) if link else "web",
                            # Görsel sadece linkten doldurulan link hâlâ aynıysa kaydedilir
                            "Gorsel": meta.get("image", "") if meta.get("url") == link else "",
                            "EklenmeTarihi": pd.Timestamp.now(tz=APP_TZ).strftime("%Y-%m-%d"),
                            "SonGosterim": "",
                            "HatirlamaSayisi": 0,
                            "Durum": "hazir",
                        }
                    ]
                )
                # mode='a' ile ekleme kolon sayısı değişince CSV'yi bozar; dosyayı tam şemayla yeniden yaz
                all_rows = pd.concat([current_rows, new_data], ignore_index=True)
                all_rows[COLUMNS].to_csv(DATA_FILE, index=False)

                st.session_state.data_saved = True
                _invalidate_data_caches()
                st.success("Eklendi!")
                st.rerun()
        else:
            st.warning("Başlık ve Açıklama zorunludur!")

    st.divider()
    st.header("💾 Yedekleme")

    if not df.empty:
        csv = df[COLUMNS].to_csv(index=False).encode("utf-8")
        st.download_button(
            "📥 Veri Setini İndir (CSV)",
            csv,
            "my_semantic_brain_backup.csv",
            "text/csv",
        )

    uploaded_file = st.file_uploader("📤 Yedekten Yükle (CSV)", type="csv")

    if uploaded_file is not None:
        if st.button("📤 Yedeği Uygula", width="stretch"):
            try:
                uploaded_df = pd.read_csv(uploaded_file)
                required_cols = ["Baslik", "Link", "Aciklama", "Tags"]
                if all(col in uploaded_df.columns for col in required_cols):
                    uploaded_df["Tags"] = (
                        uploaded_df["Tags"].fillna("").astype(str).apply(clean_tags_cached)
                    )
                    for col in COLUMNS:
                        if col not in uploaded_df.columns:
                            uploaded_df[col] = ""
                    extra = ["Link", "Kaynak", "Gorsel", "EklenmeTarihi"]
                    uploaded_df[extra] = uploaded_df[extra].fillna("").astype(str)
                    uploaded_df["Kaynak"] = [
                        k or (detect_source(canonical_url(link)) if canonical_url(link) else "web")
                        for k, link in zip(uploaded_df["Kaynak"], uploaded_df["Link"])
                    ]
                    uploaded_df = ensure_recall_columns(uploaded_df)
                    uploaded_df[COLUMNS].to_csv(DATA_FILE, index=False)
                    _invalidate_data_caches()
                    st.success("✅ Yüklendi! Yenileniyor...")
                    st.rerun()
                else:
                    st.error("❌ Hatalı CSV formatı.")
            except Exception as e:
                st.error(f"Hata: {e}")


# --- ANA FİLTRELEME ---
filtered_df = df.copy()
if not show_archived:
    filtered_df = filtered_df[filtered_df["Durum"] != DURUM_ARSIV]
if selected_tags:
    def check_tags(row_tags):
        row_tag_list = [t.strip() for t in str(row_tags).split(",") if t.strip()]
        if use_and_logic:
            return all(tag in row_tag_list for tag in selected_tags)
        return any(tag in row_tag_list for tag in selected_tags)

    mask = filtered_df["Tags"].apply(check_tags)
    filtered_df = filtered_df[mask]


# --- SEKMELER ---
tab1, tab2, tab3, tab4 = st.tabs(
    ["🔍 Liste & Arama", "🌌 Semantik Galaksi", "🛠️ Veri Yönetimi", "☁️ Analiz"]
)

with tab1:
    render_recall_section(df)
    if "lucky_selection" not in st.session_state:
        st.session_state.lucky_selection = None
    if "search_query_input" not in st.session_state:
        st.session_state.search_query_input = ""

    col_search, col_lucky = st.columns([4.2, 1.4])

    with col_search:
        search_query = st.text_input("Akıllı Arama", key="search_query_input")

    with col_lucky:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        st.button(
            "🎲 Şanslıyım",
            on_click=pick_lucky_callback,
            args=(filtered_df,),
            width="stretch",
        )

    col_thresh, _ = st.columns([2, 4])
    with col_thresh:
        min_score = st.slider("Min. Alaka Eşiği", 0.0, 0.8, 0.0, 0.05)

    if "result_limit" not in st.session_state:
        st.session_state.result_limit = 10
    if "last_query" not in st.session_state:
        st.session_state.last_query = ""

    # Kullanıcı şanslı seçimin başlığından farklı bir arama yazdıysa eski seçimi temizle
    if (
        st.session_state.lucky_selection is not None
        and search_query != st.session_state.lucky_selection["Baslik"]
    ):
        st.session_state.lucky_selection = None

    query_text_for_model = search_query
    is_lucky_active = (
        st.session_state.lucky_selection is not None
        and search_query == st.session_state.lucky_selection["Baslik"]
    )
    if is_lucky_active:
        query_text_for_model = st.session_state.lucky_selection["Aciklama"]
        st.success(f"🎲 **Şansına bu çıktı:** {st.session_state.lucky_selection['Baslik']}")

    if query_text_for_model != st.session_state.last_query:
        st.session_state.result_limit = 10
        st.session_state.last_query = query_text_for_model

    if not filtered_df.empty:
        display_df = filtered_df.copy()

        if query_text_for_model and embeddings.size > 0:
            query_vec = np.asarray(
                model.encode([query_text_for_model], normalize_embeddings=True),
                dtype=np.float32,
            )
            hybrid_scores, _, _ = compute_hybrid_scores(
                embeddings, query_vec, df, query_text_for_model
            )
            df["Benzerlik"] = hybrid_scores
            display_df["Benzerlik"] = df.loc[display_df.index, "Benzerlik"]
            display_df = display_df.sort_values(by="Benzerlik", ascending=False)
            if min_score > 0.0:
                display_df = display_df[display_df["Benzerlik"] >= min_score]

            if is_lucky_active:
                st.write(f"**'{st.session_state.lucky_selection['Baslik']}'** ve benzerleri:")
            else:
                st.write(f"**'{search_query}'** için sonuçlar ({len(display_df)} kayıt):")
        else:
            label = "VE" if use_and_logic else "VEYA"
            msg = f"🏷️ **Seçili etiketlere ({label}) göre**" if selected_tags else "Tüm kayıtlar:"
            st.write(f"{msg} ({len(display_df)} kayıt)")

        total_results = len(display_df)
        results = display_df.head(st.session_state.result_limit)

        if not results.empty:
            for _, row in results.iterrows():
                score_text = ""
                if query_text_for_model and "Benzerlik" in row:
                    sc = float(row["Benzerlik"])
                    st.progress(max(0.0, min(1.0, sc)))
                    score_text = f"• {relevance_badge(sc)} ({sc:.2f})"

                safe_url = safe_display_url(row["Link"])
                link_md = f"\n\n[🔗 Git]({safe_url})" if safe_url else ""
                st.info(
                    f"**{row['Baslik']}** {score_text} | 🏷️ {row['Tags']}\n\n"
                    f"{row['Aciklama']}{link_md}"
                )

            if st.session_state.result_limit < total_results:
                if st.button(
                    f"👇 Daha Fazla Göster ({st.session_state.result_limit} / {total_results})",
                    width="stretch",
                ):
                    st.session_state.result_limit += 10
                    st.rerun()
        else:
            st.warning("Sonuç yok.")
    else:
        st.write("Veri yok.")

with tab2:
    if not filtered_df.empty:
        label = "VE" if use_and_logic else "VEYA"
        msg = (
            f"🌌 Galaksi **{', '.join(selected_tags)}** ({label})"
            if selected_tags
            else "🌌 Galaksi Görünümü"
        )
        col_msg, col_refit = st.columns([4, 1.5])
        with col_msg:
            st.write(msg)
            st.caption(
                f"Vektör önbelleği: {embed_stats['cached']} önbellekten, "
                f"{embed_stats['computed']} yeni hesaplandı"
            )
        with col_refit:
            st.button(
                "🔄 Galaksiyi Yeniden Hizala",
                on_click=refit_galaxy_callback,
                width="stretch",
            )

        active_galaxy_query = (
            search_query.strip()
            if (query_text_for_model and "Benzerlik" in df.columns)
            else ""
        )
        filtered_indices = filtered_df.index.to_numpy()
        filtered_emb = (
            embeddings[filtered_indices]
            if embeddings.size > 0
            else np.empty((0, 0), dtype=np.float32)
        )
        q_scores_tuple = (
            tuple(float(v) for v in df.loc[filtered_df.index, "Benzerlik"])
            if active_galaxy_query
            else None
        )

        galaxy_html = build_galaxy_html(
            tuple(
                zip(
                    filtered_df["x"].astype(float),
                    filtered_df["y"].astype(float),
                    filtered_df["z"].astype(float),
                )
            ),
            tuple(filtered_df["Baslik"].astype(str)),
            tuple(filtered_df["Aciklama"].astype(str)),
            tuple(filtered_df["Link"].astype(str)),
            tuple(filtered_df["Tags"].astype(str)),
            tuple(filtered_df["Kaynak"].astype(str)),
            filtered_emb,
            query_text=active_galaxy_query,
            query_scores_tuple=q_scores_tuple,
        )
        st.iframe(galaxy_html, height=680)
    else:
        st.write("Veri yok.")

with tab3:
    st.header("Veri Tabanını Düzenle")
    st.info("Silmek için kutucuğu işaretleyip Kaydet'e basın.")
    if not df.empty:
        edit_data = df.copy()
        edit_data.insert(0, "Sil", False)
        # Form şart: form olmadan tablodaki son hücre düzenlemesi, Kaydet tıklamasından SONRA sunucuya
        # ulaşıyor ve dosyaya yazılmıyordu. Formda düzenlemeler butonla birlikte tek seferde gönderilir.
        with st.form("veri_duzenle_formu"):
            edited_df = st.data_editor(
                edit_data[["Sil"] + COLUMNS],
                num_rows="dynamic",
                width="stretch",
                key="data_editor",
                column_config={
                    "Sil": st.column_config.CheckboxColumn("Sil?", width="small"),
                    "Gorsel": st.column_config.ImageColumn("Görsel", width="small"),
                    "Kaynak": st.column_config.TextColumn("Kaynak", disabled=True),
                    "EklenmeTarihi": st.column_config.TextColumn("Tarih", disabled=True),
                    "SonGosterim": st.column_config.TextColumn("Son Hatırlatma", disabled=True),
                    "HatirlamaSayisi": st.column_config.NumberColumn("Hatırlandı", disabled=True),
                    "Durum": st.column_config.SelectboxColumn("Durum", options=list(DURUMLAR), required=True),
                },
            )
            kaydet_tiklandi = st.form_submit_button("💾 Değişiklikleri Kaydet")
        if kaydet_tiklandi:
            edited_df = edited_df.reset_index(drop=True)
            sil_mask = edited_df["Sil"].fillna(False).astype(bool)
            if sil_mask.any():
                st.toast(f"{int(sil_mask.sum())} kayıt silindi.", icon="🗑️")
                edited_df = edited_df[~sil_mask]
            edited_df = edited_df.drop(columns=["Sil"])

            err_title = (
                edited_df["Baslik"].isnull().any()
                or (edited_df["Baslik"].astype(str).str.strip() == "").any()
            )
            err_desc = (
                edited_df["Aciklama"].isnull().any()
                or (edited_df["Aciklama"].astype(str).str.strip() == "").any()
            )

            if err_title or err_desc:
                st.error("❌ Hata: Başlık veya Açıklama boş olamaz!")
            else:
                edited_df["Tags"] = (
                    edited_df["Tags"].fillna("").astype(str).apply(clean_tags_cached)
                )
                edited_df = ensure_recall_columns(edited_df)
                edited_df[COLUMNS].to_csv(DATA_FILE, index=False)
                _invalidate_data_caches()
                st.success("✅ Güncellendi!")
                st.rerun()
    else:
        st.write("Veri yok.")

with tab4:
    st.header("☁️ İçerik Analizi")
    target_df = filtered_df if not filtered_df.empty else pd.DataFrame()

    if not target_df.empty:
        analysis_type = st.radio(
            "Analiz Kaynağı:", ["Etiketler", "Açıklamalar"], horizontal=True
        )
        stopwords = load_stopwords_cached()
        words_tuple, top_10 = compute_analytics_data(
            tuple(target_df["Aciklama"].fillna("").astype(str)),
            tuple(target_df["Tags"].fillna("").astype(str)),
            analysis_type,
            tuple(sorted(stopwords)),
        )

        if words_tuple:
            fig_pie, fig_bar = build_analytics_charts(top_10)
            col1, col2 = st.columns([1, 1])
            with col1:
                st.subheader("🥧 Dağılım")
                st.plotly_chart(fig_pie, width="stretch", theme=None)
            with col2:
                st.subheader("📊 Sıralama")
                st.plotly_chart(fig_bar, width="stretch", theme=None)

            st.subheader(f"☁️ {analysis_type} Bulutu")
            wc_image = generate_wordcloud_image(words_tuple)
            st.image(wc_image, width="stretch")
        else:
            st.warning("Yeterli kelime yok.")
    else:
        st.info("Veri yok.")
