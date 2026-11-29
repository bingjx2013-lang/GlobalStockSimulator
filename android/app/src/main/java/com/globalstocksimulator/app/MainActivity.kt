package com.globalstocksimulator.app

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.Article
import androidx.compose.material.icons.filled.Logout
import androidx.compose.material.icons.filled.OpenInNew
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.ShowChart
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.StarBorder
import androidx.compose.material.icons.filled.SwapVert
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.google.gson.JsonObject
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import retrofit2.HttpException
import java.text.SimpleDateFormat
import java.util.Locale
import kotlin.math.max

private val Navy = Color(0xFF061522)
private val Panel = Color(0xFF0E2333)
private val Cyan = Color(0xFF43D9C7)
private val TextMain = Color(0xFFF2F7FA)
private val TextMuted = Color(0xFF8FA9B8)
private val Up = Color(0xFF34D399)
private val Down = Color(0xFFFF7A86)
private val Warn = Color(0xFFFFC857)
private const val DEFAULT_BASE = "https://global-stock-simulator.onrender.com"

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val masterKey = MasterKey.Builder(this)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build()
        val prefs = EncryptedSharedPreferences.create(
            this, "gss_secure", masterKey,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
        )
        setContent {
            MaterialTheme(colorScheme = darkColorScheme(primary = Cyan, background = Navy, surface = Panel)) {
                GssApp(prefs)
            }
        }
    }
}

@Composable
private fun GssApp(prefs: android.content.SharedPreferences) {
    var base by remember { mutableStateOf(prefs.getString("server", DEFAULT_BASE) ?: DEFAULT_BASE) }
    var token by remember { mutableStateOf(prefs.getString("token", "") ?: "") }
    var me by remember { mutableStateOf<Me?>(null) }
    var quotes by remember { mutableStateOf<List<Quote>>(emptyList()) }
    var instruments by remember { mutableStateOf<List<Instrument>>(emptyList()) }
    var news by remember { mutableStateOf<List<NewsItem>>(emptyList()) }
    var portfolio by remember { mutableStateOf<Portfolio?>(null) }
    var orders by remember { mutableStateOf<List<OrderItem>>(emptyList()) }
    var watchlist by remember { mutableStateOf(prefs.getStringSet("watchlist", setOf("AAPL", "MSFT", "600519", "0700", "NVDA"))?.toSet() ?: emptySet()) }
    var selectedQuote by remember { mutableStateOf<Quote?>(null) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var tab by remember { mutableIntStateOf(0) }
    var refreshKey by remember { mutableIntStateOf(0) }
    val api = remember(base) { ApiFactory.create(base) }
    val scope = rememberCoroutineScope()

    fun auth() = "Bearer $token"
    fun reload() { refreshKey++ }

    LaunchedEffect(token, refreshKey) {
        if (token.isBlank()) return@LaunchedEffect
        loading = true
        error = null
        try {
            me = withContext(Dispatchers.IO) { parseMe(api.me(auth())) }
            quotes = withContext(Dispatchers.IO) { parseQuotes(api.quotes(auth())) }
            instruments = withContext(Dispatchers.IO) { parseInstruments(api.instruments(auth())) }
            news = withContext(Dispatchers.IO) { parseNews(api.news(auth())) }
            portfolio = withContext(Dispatchers.IO) { parsePortfolio(api.portfolio(auth())) }
            orders = withContext(Dispatchers.IO) { parseOrders(api.orders(auth())) }
        } catch (e: Exception) {
            error = friendlyError(e)
        } finally {
            loading = false
        }
    }

    Surface(Modifier.fillMaxSize(), color = Navy) {
        when {
            token.isBlank() -> LoginScreen(
                base = base,
                onBaseChange = { base = it },
                onLoggedIn = { newToken, newBase ->
                    token = newToken
                    base = newBase
                    prefs.edit().putString("token", newToken).putString("server", newBase).apply()
                    reload()
                }
            )
            selectedQuote != null -> QuoteDetailScreen(
                quote = selectedQuote!!,
                api = api,
                token = token,
                onBack = { selectedQuote = null },
                onOrderPlaced = { reload() }
            )
            else -> MainShell(
                api = api,
                token = token,
                tab = tab,
                onTab = { tab = it },
                me = me,
                quotes = quotes,
                instruments = instruments,
                news = news,
                portfolio = portfolio,
                orders = orders,
                watchlist = watchlist,
                onToggleWatch = { marketKey ->
                    val legacySymbol = marketKey.substringAfter(':', marketKey)
                    watchlist = when {
                        marketKey in watchlist -> watchlist - marketKey
                        legacySymbol in watchlist -> watchlist - legacySymbol
                        else -> watchlist + marketKey
                    }
                    prefs.edit().putStringSet("watchlist", watchlist).apply()
                },
                base = base,
                onBaseChange = { newBase -> base = newBase.trim(); prefs.edit().putString("server", newBase.trim()).apply() },
                loading = loading,
                error = error,
                onRefresh = { reload() },
                onSelectQuote = { selectedQuote = it },
                onLogout = {
                    token = ""
                    me = null
                    prefs.edit().remove("token").apply()
                }
            )
        }
    }
}

@Composable
private fun LoginScreen(
    base: String,
    onBaseChange: (String) -> Unit,
    onLoggedIn: (String, String) -> Unit
) {
    var email by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var register by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    fun submit() {
        if (email.isBlank() || password.length < 8) {
            error = "请输入邮箱和至少 8 位密码"
            return
        }
        busy = true
        error = null
        scope.launch {
            try {
                val api = ApiFactory.create(base)
                val body = JsonObject().apply {
                    addProperty("email", email.trim())
                    addProperty("password", password)
                }
                val response = withContext(Dispatchers.IO) {
                    if (register) api.register(body) else api.login(body)
                }
                val newToken = response.string("access_token")
                if (newToken.isBlank()) throw IllegalStateException("服务端未返回登录令牌")
                onLoggedIn(newToken, base.trim())
            } catch (e: Exception) {
                error = friendlyError(e)
            } finally {
                busy = false
            }
        }
    }

    Column(
        Modifier.fillMaxSize().padding(horizontal = 24.dp, vertical = 32.dp),
        verticalArrangement = Arrangement.Center
    ) {
        Text("GLOBAL STOCK", color = Cyan, fontSize = 13.sp, fontWeight = FontWeight.Bold, letterSpacing = 2.sp)
        Text("SIMULATOR", color = TextMuted, fontSize = 11.sp, letterSpacing = 3.sp)
        Spacer(Modifier.height(28.dp))
        Text(if (register) "创建模拟账户" else "登录交易终端", color = TextMain, fontSize = 26.sp, fontWeight = FontWeight.Bold)
        Text("虚拟资金 · 纸上交易 · 真实行情参考", color = TextMuted, fontSize = 13.sp, modifier = Modifier.padding(top = 6.dp))
        Spacer(Modifier.height(24.dp))
        OutlinedTextField(
            value = base,
            onValueChange = onBaseChange,
            label = { Text("服务端地址") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth()
        )
        Spacer(Modifier.height(10.dp))
        OutlinedTextField(
            value = email,
            onValueChange = { email = it },
            label = { Text("邮箱") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
            modifier = Modifier.fillMaxWidth()
        )
        Spacer(Modifier.height(10.dp))
        OutlinedTextField(
            value = password,
            onValueChange = { password = it },
            label = { Text("密码") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
            modifier = Modifier.fillMaxWidth()
        )
        if (error != null) {
            Text(error!!, color = Down, fontSize = 12.sp, modifier = Modifier.padding(top = 10.dp))
        }
        Spacer(Modifier.height(18.dp))
        Button(
            onClick = { submit() },
            enabled = !busy,
            modifier = Modifier.fillMaxWidth().height(50.dp)
        ) {
            if (busy) CircularProgressIndicator(color = Navy, modifier = Modifier.size(20.dp), strokeWidth = 2.dp)
            else Text(if (register) "注册并进入" else "登录", fontWeight = FontWeight.Bold)
        }
        Spacer(Modifier.height(8.dp))
        TextButton(onClick = { register = !register }, modifier = Modifier.fillMaxWidth()) {
            Text(if (register) "已有账户？返回登录" else "没有账户？立即注册", color = Cyan)
        }
        Text("开发测试版本 · 不构成投资建议", color = TextMuted, fontSize = 11.sp, modifier = Modifier.padding(top = 18.dp))
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun MainShell(
    api: GssApi,
    token: String,
    tab: Int,
    onTab: (Int) -> Unit,
    me: Me?,
    quotes: List<Quote>,
    instruments: List<Instrument>,
    news: List<NewsItem>,
    portfolio: Portfolio?,
    orders: List<OrderItem>,
    watchlist: Set<String>,
    onToggleWatch: (String) -> Unit,
    base: String,
    onBaseChange: (String) -> Unit,
    loading: Boolean,
    error: String?,
    onRefresh: () -> Unit,
    onSelectQuote: (Quote) -> Unit,
    onLogout: () -> Unit
) {
    val titles = listOf("行情", "自选", "资讯", "交易", "我的")
    Scaffold(
        containerColor = Navy,
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text("GLOBAL STOCK", color = Cyan, fontSize = 10.sp, letterSpacing = 2.sp, fontWeight = FontWeight.Bold)
                        Text(titles[tab], color = TextMain, fontSize = 20.sp, fontWeight = FontWeight.Bold)
                    }
                },
                actions = {
                    if (loading) CircularProgressIndicator(color = Cyan, modifier = Modifier.size(22.dp), strokeWidth = 2.dp)
                    IconButton(onClick = onRefresh) { Icon(Icons.Default.Refresh, contentDescription = "刷新", tint = TextMuted) }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = Navy)
            )
        },
        bottomBar = {
            NavigationBar(containerColor = Panel) {
                val icons = listOf(Icons.Default.ShowChart, Icons.Default.Star, Icons.Default.Article, Icons.Default.SwapVert, Icons.Default.Person)
                titles.forEachIndexed { index, title ->
                    NavigationBarItem(
                        selected = tab == index,
                        onClick = { onTab(index) },
                        icon = { Icon(icons[index], contentDescription = title) },
                        label = { Text(title, fontSize = 10.sp) }
                    )
                }
            }
        }
    ) { padding ->
        Column(Modifier.fillMaxSize().padding(padding)) {
            if (error != null) {
                Text(error, color = Down, fontSize = 12.sp, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp))
            }
            when (tab) {
                0 -> MarketsScreen(api, token, quotes, instruments, watchlist, onToggleWatch, onRefresh, onSelectQuote)
                1 -> WatchlistScreen(quotes, watchlist, onToggleWatch, onSelectQuote)
                2 -> NewsScreen(news)
                3 -> TradingScreen(portfolio, orders)
                else -> ProfileScreen(me, onLogout, quotes, base, onBaseChange)
            }
        }
    }
}

@Composable
private fun MarketsScreen(
    api: GssApi,
    token: String,
    quotes: List<Quote>,
    instruments: List<Instrument>,
    watchlist: Set<String>,
    onToggleWatch: (String) -> Unit,
    onRefresh: () -> Unit,
    onSelect: (Quote) -> Unit
) {
    var query by remember { mutableStateOf("") }
    var remoteResults by remember { mutableStateOf<List<Instrument>>(emptyList()) }
    var searching by remember { mutableStateOf(false) }
    var importing by remember { mutableStateOf(false) }
    var searchError by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val merged = remember(quotes, instruments) { mergeQuotes(quotes, instruments) }
    val filtered = remember(merged, query) {
        val q = query.trim().lowercase()
        if (q.isEmpty()) merged else merged.filter { it.symbol.lowercase().contains(q) || it.name.lowercase().contains(q) }
    }
    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 16.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        item {
            OutlinedTextField(
                value = query,
                onValueChange = { query = it; remoteResults = emptyList(); searchError = null },
                placeholder = { Text("搜索本地行情或全球证券代码/名称", color = TextMuted) },
                leadingIcon = { Icon(Icons.Default.Search, contentDescription = null, tint = TextMuted) },
                singleLine = true,
                modifier = Modifier.fillMaxWidth()
            )
            Spacer(Modifier.height(8.dp))
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    enabled = query.trim().isNotEmpty() && !searching && !importing,
                    onClick = {
                        scope.launch {
                            searching = true
                            searchError = null
                            try {
                                val result = withContext(Dispatchers.IO) {
                                    api.searchCatalog("Bearer $token", query.trim(), 40)
                                }
                                remoteResults = parseInstruments(result)
                            } catch (e: Exception) {
                                searchError = friendlyError(e)
                            } finally {
                                searching = false
                            }
                        }
                    }
                ) {
                    if (searching) CircularProgressIndicator(color = Navy, modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                    else Text("搜索全球证券")
                }
                Text("搜索供应商证券目录；未配置密钥时仅查本地目录", color = TextMuted, fontSize = 9.sp, modifier = Modifier.weight(1f))
            }
            if (searchError != null) Text(searchError!!, color = Down, fontSize = 11.sp, modifier = Modifier.padding(top = 6.dp))
        }
        item {
            Row(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                Text("全球市场 · ${filtered.size} 个标的", color = TextMuted, fontSize = 11.sp)
                Text(dataStatusSummary(filtered), color = Cyan, fontSize = 10.sp)
            }
        }
        if (remoteResults.isNotEmpty()) {
            item { Text("搜索结果 · ${remoteResults.size} 个", color = Cyan, fontSize = 12.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 4.dp)) }
            items(remoteResults, key = { "${it.exchange}:${it.symbol}" }) { instrument ->
                Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth()) {
                    Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(instrument.symbol, color = TextMain, fontWeight = FontWeight.Bold, fontSize = 15.sp)
                            Text(instrument.name, color = TextMuted, fontSize = 11.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Text("${instrument.exchange} · ${instrument.currency}", color = TextMuted, fontSize = 10.sp)
                        }
                        OutlinedButton(
                            enabled = !importing,
                            onClick = {
                                scope.launch {
                                    importing = true
                                    searchError = null
                                    try {
                                        val body = JsonObject().apply {
                                            addProperty("symbol", instrument.symbol)
                                            addProperty("exchange_code", instrument.exchange)
                                        }
                                        val response = withContext(Dispatchers.IO) {
                                            api.importInstrument("Bearer $token", body)
                                        }
                                        val quote = parseImportedQuote(response)
                                        onRefresh()
                                        if (quote.price > 0) onSelect(quote)
                                        else searchError = "已导入 ${quote.symbol}，但当前没有可用报价；可刷新或稍后重试。"
                                    } catch (e: Exception) {
                                        searchError = friendlyError(e)
                                    } finally {
                                        importing = false
                                    }
                                }
                            }
                        ) { Text(if (importing) "导入中" else "导入", color = Cyan, fontSize = 11.sp) }
                    }
                }
            }
        }
        if (filtered.isEmpty()) item { EmptyCard("暂无行情数据，点击右上角刷新") }
        items(filtered, key = { "${it.exchange}:${it.symbol}" }) { quote ->
            val key = "${quote.exchange}:${quote.symbol}"
            QuoteRow(quote, key in watchlist || quote.symbol in watchlist, { onToggleWatch(key) }) { onSelect(quote) }
        }
    }
}

@Composable
private fun WatchlistScreen(quotes: List<Quote>, watchlist: Set<String>, onToggleWatch: (String) -> Unit, onSelect: (Quote) -> Unit) {
    val list = quotes.filter { it.symbol in watchlist || "${it.exchange}:${it.symbol}" in watchlist }
    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 16.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        item { Text("默认自选 · ${list.size} 个", color = TextMuted, fontSize = 11.sp) }
        if (list.isEmpty()) item { EmptyCard("暂无自选行情，稍后刷新") }
        items(list, key = { "${it.exchange}:${it.symbol}" }) { quote ->
            val key = "${quote.exchange}:${quote.symbol}"
            QuoteRow(quote, true, { onToggleWatch(key) }) { onSelect(quote) }
        }
    }
}

@Composable
private fun QuoteRow(quote: Quote, watched: Boolean, onToggleWatch: () -> Unit, onClick: () -> Unit) {
    val change = quote.changePct
    val color = when {
        change == null -> TextMuted
        change >= 0 -> Up
        else -> Down
    }
    Card(
        Modifier.fillMaxWidth().clickable(onClick = onClick),
        colors = CardDefaults.cardColors(containerColor = Panel),
        shape = RoundedCornerShape(14.dp)
    ) {
        Row(Modifier.fillMaxWidth().padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(quote.symbol, color = TextMain, fontSize = 16.sp, fontWeight = FontWeight.Bold)
                    Spacer(Modifier.width(8.dp))
                    Text(statusLabel(quote.status), color = statusColor(quote.status), fontSize = 9.sp)
                }
                Text(quote.name, color = TextMuted, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(quote.currency + " · " + quote.exchange, color = TextMuted, fontSize = 10.sp)
            }
            Column(horizontalAlignment = Alignment.End) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = onToggleWatch, modifier = Modifier.size(30.dp)) {
                        Icon(if (watched) Icons.Default.Star else Icons.Default.StarBorder, contentDescription = "自选", tint = if (watched) Cyan else TextMuted)
                    }
                    Text(if (quote.price > 0) formatPrice(quote.price) else "—", color = TextMain, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
                }
                Text(
                    change?.let { (if (it >= 0) "+" else "") + String.format(Locale.US, "%.2f%%", it) } ?: "—",
                    color = color, fontSize = 12.sp, fontWeight = FontWeight.Medium
                )
            }
        }
    }
}

@Composable
private fun QuoteDetailScreen(
    quote: Quote,
    api: GssApi,
    token: String,
    onBack: () -> Unit,
    onOrderPlaced: () -> Unit
) {
    var candles by remember { mutableStateOf<List<Candle>>(emptyList()) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var orderSide by remember { mutableStateOf<String?>(null) }
    var interval by remember { mutableStateOf("1d") }
    val scope = rememberCoroutineScope()

    LaunchedEffect(quote.symbol, quote.exchange, interval) {
        loading = true
        try {
            candles = withContext(Dispatchers.IO) { parseCandles(api.candles("Bearer $token", quote.symbol, interval, quote.exchange)) }
        } catch (e: Exception) {
            error = friendlyError(e)
        } finally {
            loading = false
        }
    }

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().background(Panel).padding(horizontal = 8.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onBack) { Icon(Icons.Default.ArrowBack, contentDescription = "返回", tint = TextMain) }
            Column(Modifier.weight(1f)) {
                Text(quote.symbol, color = TextMain, fontSize = 19.sp, fontWeight = FontWeight.Bold)
                Text(quote.name, color = TextMuted, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Text(statusLabel(quote.status), color = statusColor(quote.status), fontSize = 10.sp)
        }
        LazyColumn(
            Modifier.fillMaxSize(),
            contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            item {
                Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(18.dp)) {
                    Column(Modifier.padding(18.dp)) {
                        Row(verticalAlignment = Alignment.Bottom) {
                            Text(if (quote.price > 0) formatPrice(quote.price) else "—", color = TextMain, fontSize = 36.sp, fontWeight = FontWeight.Bold)
                            Spacer(Modifier.width(10.dp))
                            quote.changePct?.let {
                                Text(
                                    (if (it >= 0) "+" else "") + String.format(Locale.US, "%.2f%%", it),
                                    color = if (it >= 0) Up else Down,
                                    fontSize = 14.sp,
                                    modifier = Modifier.padding(bottom = 7.dp)
                                )
                            }
                        }
                        Text("${quote.currency} · ${quote.exchange} · 来源 ${quote.source.ifBlank { "—" }}", color = TextMuted, fontSize = 11.sp)
                        Text("观察时间 ${shortTime(quote.observedAt)}", color = TextMuted, fontSize = 10.sp)
                    }
                }
            }
            item {
                Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(18.dp)) {
                    Column(Modifier.padding(14.dp)) {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                            Text(if (interval == "1d") "近 1 个月 K 线" else "当日分时", color = TextMuted, fontSize = 11.sp)
                            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                listOf("1m", "5m", "1d").forEach { value ->
                                    TextButton(onClick = { interval = value }, contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 8.dp, vertical = 0.dp)) {
                                        Text(value, color = if (interval == value) Cyan else TextMuted, fontSize = 11.sp)
                                    }
                                }
                            }
                        }
                        Spacer(Modifier.height(8.dp))
                        if (loading) Box(Modifier.fillMaxWidth().height(170.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator(color = Cyan) }
                        else if (candles.size < 2) Box(Modifier.fillMaxWidth().height(170.dp), contentAlignment = Alignment.Center) {
                            Text(error ?: "暂无K线数据", color = TextMuted, fontSize = 12.sp)
                        } else PriceChart(candles, Modifier.fillMaxWidth().height(170.dp))
                    }
                }
            }
            item {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    Button(
                        onClick = { orderSide = "buy" },
                        modifier = Modifier.weight(1f).height(48.dp),
                        colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = Up, contentColor = Navy)
                    ) { Text("买入", fontWeight = FontWeight.Bold) }
                    Button(
                        onClick = { orderSide = "sell" },
                        modifier = Modifier.weight(1f).height(48.dp),
                        colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = Down, contentColor = Navy)
                    ) { Text("卖出", fontWeight = FontWeight.Bold) }
                }
            }
            item { EmptyCard("模拟交易 · 市价单按当前参考价撮合；限价单仅存储，不会自动追价。") }
        }
    }

    val side = orderSide
    if (side != null) {
        OrderDialog(
            quote = quote,
            side = side,
            onDismiss = { orderSide = null },
            onSubmit = { quantity, orderType, limitPrice, done ->
                scope.launch {
                    try {
                        val body = JsonObject().apply {
                            addProperty("symbol", quote.symbol)
                            addProperty("exchange_code", quote.exchange)
                            addProperty("side", side)
                            addProperty("quantity", quantity)
                            addProperty("order_type", orderType)
                            if (orderType == "limit") addProperty("limit_price", limitPrice)
                        }
                        withContext(Dispatchers.IO) { api.placeOrder("Bearer $token", body) }
                        done(null)
                        onOrderPlaced()
                    } catch (e: Exception) {
                        done(friendlyError(e))
                    }
                }
            }
        )
    }
}

@Composable
private fun PriceChart(candles: List<Candle>, modifier: Modifier = Modifier) {
    val closes = candles.map { it.close }
    val minValue = closes.minOrNull() ?: 0.0
    val maxValue = closes.maxOrNull() ?: 0.0
    val span = max(maxValue - minValue, 0.0001)
    Canvas(modifier) {
        val left = 4.dp.toPx()
        val right = size.width - 4.dp.toPx()
        val top = 8.dp.toPx()
        val bottom = size.height - 8.dp.toPx()
        val step = if (closes.size > 1) (right - left) / (closes.size - 1) else 0f
        val path = Path()
        closes.forEachIndexed { index, value ->
            val x = left + step * index
            val y = bottom - ((value - minValue) / span * (bottom - top)).toFloat()
            if (index == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        drawPath(path, color = Cyan, style = Stroke(width = 2.2.dp.toPx()))
        val area = Path().apply {
            addPath(path)
            lineTo(right, bottom)
            lineTo(left, bottom)
            close()
        }
        drawPath(area, color = Cyan.copy(alpha = 0.08f))
        drawLine(TextMuted.copy(alpha = 0.25f), Offset(left, bottom), Offset(right, bottom), 1.dp.toPx())
    }
}

@Composable
private fun OrderDialog(
    quote: Quote,
    side: String,
    onDismiss: () -> Unit,
    onSubmit: (quantity: Int, orderType: String, limitPrice: String, done: (String?) -> Unit) -> Unit
) {
    var quantity by remember { mutableStateOf("10") }
    var orderType by remember { mutableStateOf("market") }
    var limitPrice by remember { mutableStateOf(if (quote.price > 0) formatPrice(quote.price) else "") }
    var error by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    AlertDialog(
        onDismissRequest = { if (!busy) onDismiss() },
        title = { Text(if (side == "buy") "买入 ${quote.symbol}" else "卖出 ${quote.symbol}") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("参考价 ${if (quote.price > 0) formatPrice(quote.price) else "—"} ${quote.currency}", color = TextMuted, fontSize = 12.sp)
                OutlinedTextField(
                    value = quantity,
                    onValueChange = { quantity = it.filter(Char::isDigit) },
                    label = { Text("数量") },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    modifier = Modifier.fillMaxWidth()
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { orderType = "market" }, modifier = Modifier.weight(1f)) {
                        Text("市价", color = if (orderType == "market") Cyan else TextMuted)
                    }
                    OutlinedButton(onClick = { orderType = "limit" }, modifier = Modifier.weight(1f)) {
                        Text("限价", color = if (orderType == "limit") Cyan else TextMuted)
                    }
                }
                if (orderType == "limit") {
                    OutlinedTextField(
                        value = limitPrice,
                        onValueChange = { limitPrice = it },
                        label = { Text("限价") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                        modifier = Modifier.fillMaxWidth()
                    )
                }
                if (error != null) Text(error!!, color = Down, fontSize = 12.sp)
            }
        },
        confirmButton = {
            TextButton(
                enabled = !busy,
                onClick = {
                    val count = quantity.toIntOrNull()
                    if (count == null || count <= 0) {
                        error = "请输入有效数量"
                        return@TextButton
                    }
                    busy = true
                    error = null
                    onSubmit(count, orderType, limitPrice) { message ->
                        busy = false
                        if (message == null) onDismiss() else error = message
                    }
                }
            ) { Text(if (busy) "提交中…" else "确认", color = Cyan) }
        },
        dismissButton = { TextButton(onClick = { if (!busy) onDismiss() }) { Text("取消", color = TextMuted) } }
    )
}

@Composable
private fun NewsScreen(news: List<NewsItem>) {
    var selected by remember { mutableStateOf<NewsItem?>(null) }
    val context = LocalContext.current
    if (selected != null) {
        val item = selected!!
        Column(Modifier.fillMaxSize().padding(16.dp)) {
            TextButton(onClick = { selected = null }) { Text("← 返回资讯", color = Cyan) }
            Text(item.title, color = TextMain, fontSize = 22.sp, fontWeight = FontWeight.Bold)
            Text("${item.source} · ${shortTime(item.publishedAt)}", color = TextMuted, fontSize = 11.sp, modifier = Modifier.padding(vertical = 8.dp))
            Text(item.summary.ifBlank { "该资讯来自公开 RSS 源。请打开原文查看完整内容。" }, color = TextMuted, fontSize = 14.sp)
            Spacer(Modifier.height(16.dp))
            Button(
                onClick = { if (item.url.isNotBlank()) context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(item.url))) },
                enabled = item.url.isNotBlank(),
                modifier = Modifier.fillMaxWidth()
            ) {
                Icon(Icons.Default.OpenInNew, contentDescription = null)
                Spacer(Modifier.width(6.dp))
                Text("打开原文")
            }
        }
        return
    }
    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 16.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        item { Text("公开 RSS 资讯 · 非交易所授权新闻源", color = TextMuted, fontSize = 11.sp) }
        if (news.isEmpty()) item { EmptyCard("暂无资讯，稍后刷新") }
        items(news, key = { "${it.id}-${it.url}" }) { item ->
            Card(
                Modifier.fillMaxWidth().clickable { selected = item },
                colors = CardDefaults.cardColors(containerColor = Panel),
                shape = RoundedCornerShape(14.dp)
            ) {
                Column(Modifier.padding(14.dp)) {
                    Text(item.title, color = TextMain, fontSize = 15.sp, fontWeight = FontWeight.Medium, maxLines = 3, overflow = TextOverflow.Ellipsis)
                    Spacer(Modifier.height(6.dp))
                    Text("${item.source} · ${shortTime(item.publishedAt)}", color = TextMuted, fontSize = 10.sp)
                }
            }
        }
    }
}

@Composable
private fun TradingScreen(portfolio: Portfolio?, orders: List<OrderItem>) {
    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 16.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        item {
            Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(18.dp)) {
                Column(Modifier.padding(18.dp)) {
                    Text("模拟账户现金", color = TextMuted, fontSize = 11.sp)
                    Text(formatMoney(portfolio?.cashMinor ?: 0L), color = TextMain, fontSize = 30.sp, fontWeight = FontWeight.Bold)
                    Text("CNY · 仅虚拟资金", color = TextMuted, fontSize = 10.sp)
                }
            }
        }
        item { Text("持仓", color = TextMain, fontSize = 16.sp, fontWeight = FontWeight.Bold) }
        if (portfolio?.positions.isNullOrEmpty()) item { EmptyCard("暂无持仓") }
        items(portfolio?.positions ?: emptyList(), key = { it.symbol }) { position ->
            Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(12.dp)) {
                Row(Modifier.padding(13.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(position.symbol, color = TextMain, fontWeight = FontWeight.Bold)
                        Text("${position.name} · ${position.quantity} 股", color = TextMuted, fontSize = 11.sp)
                    }
                    Column(horizontalAlignment = Alignment.End) {
                        Text(position.price?.let { formatPrice(it) } ?: "—", color = TextMain)
                        Text("成本 ${formatMoney(position.avgCostMinor)}", color = TextMuted, fontSize = 10.sp)
                    }
                }
            }
        }
        item { Text("订单", color = TextMain, fontSize = 16.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(top = 4.dp)) }
        if (orders.isEmpty()) item { EmptyCard("暂无订单") }
        items(orders, key = { it.id }) { order ->
            Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(12.dp)) {
                Row(Modifier.padding(13.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("${order.side.uppercase()} ${order.symbol}", color = if (order.side == "buy") Up else Down, fontWeight = FontWeight.Bold)
                        Text("${order.orderType} · ${order.quantity} 股", color = TextMuted, fontSize = 11.sp)
                    }
                    Text(order.status, color = statusColor(order.status), fontSize = 11.sp)
                }
            }
        }
    }
}

@Composable
private fun ProfileScreen(me: Me?, onLogout: () -> Unit, quotes: List<Quote>, base: String, onBaseChange: (String) -> Unit) {
    val live = quotes.count { it.status == "real_time" }
    val delayed = quotes.count { it.status == "delayed" }
    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 16.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        item {
            Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(18.dp)) {
                Column(Modifier.padding(18.dp)) {
                    Text(me?.email ?: "—", color = TextMain, fontSize = 18.sp, fontWeight = FontWeight.Bold)
                    Text("角色 ${me?.role ?: "—"} · 模拟账户", color = TextMuted, fontSize = 11.sp)
                    Spacer(Modifier.height(8.dp))
                    Text("可用资金 ${formatMoney(me?.cashMinor ?: 0L)}", color = Cyan, fontSize = 14.sp)
                }
            }
        }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(18.dp)) {
                Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("行情连接", color = TextMain, fontWeight = FontWeight.Bold)
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text("实时行情", color = TextMuted, fontSize = 12.sp)
                        Text("$live 个", color = Up)
                    }
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text("延迟行情", color = TextMuted, fontSize = 12.sp)
                        Text("$delayed 个", color = Warn)
                    }
                    Text("公开源仅用于模拟参考，不是交易所授权实时行情。", color = TextMuted, fontSize = 10.sp)
                }
            }
        }
        item {
            Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(18.dp)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("服务端设置", color = TextMain, fontWeight = FontWeight.Bold)
                    OutlinedTextField(value = base, onValueChange = onBaseChange, label = { Text("API 服务端地址") }, singleLine = true, modifier = Modifier.fillMaxWidth())
                    Text("修改后将使用新地址重新请求 API。仅支持 HTTPS。", color = TextMuted, fontSize = 10.sp)
                }
            }
        }
        item {
            OutlinedButton(onClick = onLogout, modifier = Modifier.fillMaxWidth().height(48.dp)) {
                Icon(Icons.Default.Logout, contentDescription = null)
                Spacer(Modifier.width(6.dp))
                Text("退出登录", color = Down)
            }
        }
        item { Text("Global Stock Simulator v1.1.0 · 原生 Android", color = TextMuted, fontSize = 10.sp, modifier = Modifier.padding(top = 8.dp)) }
    }
}

@Composable
private fun EmptyCard(text: String) {
    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(14.dp)) {
        Text(text, color = TextMuted, fontSize = 12.sp, modifier = Modifier.padding(18.dp))
    }
}

private fun mergeQuotes(quotes: List<Quote>, instruments: List<Instrument>): List<Quote> {
    fun key(symbol: String, exchange: String) = "${exchange.uppercase(Locale.US)}:${symbol.uppercase(Locale.US)}"
    if (quotes.isEmpty()) {
        return instruments.map { Quote(it.symbol, it.name, it.exchange, it.currency, 0.0, null, "unavailable", "", "") }
    }
    val byMarketSymbol = quotes.associateBy { key(it.symbol, it.exchange) }
    val merged = instruments.map { instrument ->
        byMarketSymbol[key(instrument.symbol, instrument.exchange)]
            ?: Quote(instrument.symbol, instrument.name, instrument.exchange, instrument.currency, 0.0, null, "unavailable", "", "")
    }
    val known = instruments.map { key(it.symbol, it.exchange) }.toSet()
    return merged + quotes.filter { key(it.symbol, it.exchange) !in known }
}

private fun formatMoney(minor: Long): String = "¥" + String.format(Locale.US, "%,.2f", minor / 100.0)
private fun formatPrice(value: Double): String = String.format(Locale.US, "%,.2f", value)
private fun statusLabel(status: String): String = when (status) {
    "real_time" -> "实时"
    "delayed" -> "延迟"
    "demo" -> "演示"
    "unavailable" -> "无行情"
    else -> status
}
private fun statusColor(status: String): Color = when (status) {
    "real_time" -> Up
    "delayed" -> Warn
    "demo" -> Down
    else -> TextMuted
}
private fun dataStatusSummary(quotes: List<Quote>): String {
    val live = quotes.count { it.status == "real_time" }
    val delayed = quotes.count { it.status == "delayed" }
    return "实时 $live · 延迟 $delayed"
}
private fun shortTime(value: String): String {
    if (value.isBlank()) return "—"
    return try {
        val input = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.US)
        val date = input.parse(value.take(19))
        date?.let { SimpleDateFormat("MM-dd HH:mm", Locale.US).format(it) } ?: value.take(16)
    } catch (e: Exception) {
        value.take(16)
    }
}
private fun friendlyError(e: Exception): String {
    if (e is HttpException) {
        val body = runCatching { e.response()?.errorBody()?.string() }.getOrNull()
        return body ?: "HTTP ${e.code()}"
    }
    return e.message ?: "网络错误"
}
