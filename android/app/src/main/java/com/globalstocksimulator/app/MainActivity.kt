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
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.foundation.gestures.detectTapGestures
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
import kotlin.math.abs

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
    var moverRows by remember { mutableStateOf<List<Quote>>(emptyList()) }
    var moverDirection by remember { mutableStateOf("gainers") }
    var moversLoading by remember { mutableStateOf(false) }
    var moversError by remember { mutableStateOf<String?>(null) }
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
        item {
            Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(14.dp)) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
                        Text("覆盖证券涨跌榜", color = TextMain, fontWeight = FontWeight.Bold, fontSize = 12.sp)
                        Text("非全市场排行", color = TextMuted, fontSize = 9.sp)
                    }
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("gainers" to "涨幅榜", "losers" to "跌幅榜").forEach { (direction, label) ->
                            OutlinedButton(
                                onClick = {
                                    moverDirection = direction
                                    scope.launch {
                                        moversLoading = true
                                        moversError = null
                                        try {
                                            val result = withContext(Dispatchers.IO) { api.movers("Bearer $token", direction, 10) }
                                            moverRows = parseQuotes(result)
                                            if (moverRows.isEmpty()) moversError = "当前已覆盖证券中暂无可用排名"
                                        } catch (e: Exception) {
                                            moversError = friendlyError(e)
                                        } finally {
                                            moversLoading = false
                                        }
                                    }
                                },
                                modifier = Modifier.weight(1f)
                            ) { Text(label, color = if (moverDirection == direction) Cyan else TextMuted, fontSize = 11.sp) }
                        }
                    }
                    if (moversLoading) CircularProgressIndicator(color = Cyan, modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
                    if (moversError != null) Text(moversError!!, color = TextMuted, fontSize = 10.sp)
                    if (moverRows.isNotEmpty()) {
                        moverRows.take(5).forEach { row ->
                            Row(
                                Modifier.fillMaxWidth().clickable { onSelect(row) }.padding(vertical = 3.dp),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Column(Modifier.weight(1f)) {
                                    Text("${row.symbol} · ${row.exchange}", color = TextMain, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                                    Text(row.name, color = TextMuted, fontSize = 9.sp, maxLines = 1)
                                }
                                Text(row.changePct?.let { (if (it >= 0) "+" else "") + String.format(Locale.US, "%.2f%%", it) } ?: "—",
                                    color = if ((row.changePct ?: 0.0) >= 0) Up else Down, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                }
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
    var snapshot by remember { mutableStateOf<JsonObject?>(null) }
    var depth by remember { mutableStateOf<JsonObject?>(null) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var orderSide by remember { mutableStateOf<String?>(null) }
    var interval by remember { mutableStateOf("1d") }
    var chartStyle by remember { mutableStateOf("candle") }
    var activePanel by remember { mutableStateOf("chart") }
    var selectedCandle by remember { mutableIntStateOf(-1) }
    var indicator by remember { mutableStateOf("rsi") }
    var indicatorData by remember { mutableStateOf<JsonObject?>(null) }
    var indicatorLoading by remember { mutableStateOf(false) }
    var companyProfile by remember { mutableStateOf<JsonObject?>(null) }
    var companyStatistics by remember { mutableStateOf<JsonObject?>(null) }
    var companyLoading by remember { mutableStateOf(false) }
    var financialType by remember { mutableStateOf("income_statement") }
    var financialPeriod by remember { mutableStateOf("quarterly") }
    var financialData by remember { mutableStateOf<JsonObject?>(null) }
    var financialLoading by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val auth = "Bearer $token"

    LaunchedEffect(quote.symbol, quote.exchange, interval) {
        loading = true
        error = null
        selectedCandle = -1
        try {
            val chart = withContext(Dispatchers.IO) { api.candles(auth, quote.symbol, interval, quote.exchange) }
            candles = parseCandles(chart)
            if (candles.isEmpty()) error = chart.string("provider_error").ifBlank { "当前周期暂无可用 K 线" }
        } catch (e: Exception) {
            candles = emptyList()
            error = friendlyError(e)
        }
        try {
            val result = withContext(Dispatchers.IO) { api.snapshot(auth, quote.symbol, quote.exchange) }
            snapshot = result.getAsJsonObject("quote")
        } catch (_: Exception) {
            snapshot = null
        }
        try {
            depth = withContext(Dispatchers.IO) { api.depth(auth, quote.symbol, quote.exchange) }
        } catch (_: Exception) {
            depth = null
        }
        loading = false
    }

    LaunchedEffect(activePanel, indicator, quote.symbol, quote.exchange, interval) {
        if (activePanel == "technical") {
            indicatorLoading = true
            indicatorData = null
            try {
                indicatorData = withContext(Dispatchers.IO) {
                    api.technicals(auth, quote.symbol, quote.exchange, interval, indicator, 14)
                }
            } catch (e: Exception) {
                indicatorData = JsonObject().apply {
                    addProperty("available", false)
                    addProperty("provider_error", friendlyError(e))
                }
            } finally {
                indicatorLoading = false
            }
        }
    }

    LaunchedEffect(activePanel, quote.symbol, quote.exchange) {
        if (activePanel == "company" && companyProfile == null) {
            companyLoading = true
            try {
                companyProfile = withContext(Dispatchers.IO) {
                    api.fundamentals(auth, quote.symbol, quote.exchange, "profile")
                }
                companyStatistics = withContext(Dispatchers.IO) {
                    api.fundamentals(auth, quote.symbol, quote.exchange, "statistics")
                }
            } catch (_: Exception) {
                // Each dataset carries its own availability/error state.
            } finally {
                companyLoading = false
            }
        }
    }

    LaunchedEffect(activePanel, financialType, financialPeriod, quote.symbol, quote.exchange) {
        if (activePanel == "financials") {
            financialLoading = true
            financialData = null
            try {
                financialData = withContext(Dispatchers.IO) {
                    api.fundamentals(auth, quote.symbol, quote.exchange, financialType, financialPeriod, 8)
                }
            } catch (e: Exception) {
                financialData = JsonObject().apply {
                    addProperty("available", false)
                    addProperty("provider_error", friendlyError(e))
                }
            } finally {
                financialLoading = false
            }
        }
    }

    val snapshotQuote = snapshot
    val dayOpen = snapshotQuote?.doubleOrNull("day_open")
    val dayHigh = snapshotQuote?.doubleOrNull("day_high")
    val dayLow = snapshotQuote?.doubleOrNull("day_low")
    val previousClose = snapshotQuote?.doubleOrNull("previous_close")
    val bestBid = snapshotQuote?.doubleOrNull("bid")
    val bestAsk = snapshotQuote?.doubleOrNull("ask")
    val displayPrice = snapshotQuote?.doubleOrNull("price") ?: quote.price

    Column(Modifier.fillMaxSize()) {
        Row(
            Modifier.fillMaxWidth().background(Panel).padding(horizontal = 8.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            IconButton(onClick = onBack) { Icon(Icons.Default.ArrowBack, contentDescription = "返回", tint = TextMain) }
            Column(Modifier.weight(1f)) {
                Text(quote.symbol, color = TextMain, fontSize = 19.sp, fontWeight = FontWeight.Bold)
                Text("${quote.name} · ${quote.exchange}", color = TextMuted, fontSize = 10.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(statusLabel(quote.status), color = statusColor(quote.status), fontSize = 10.sp)
                Text(snapshotQuote?.string("source")?.ifBlank { quote.source } ?: quote.source, color = TextMuted, fontSize = 9.sp)
            }
        }

        Row(
            Modifier.fillMaxWidth().background(Navy).padding(horizontal = 8.dp, vertical = 4.dp),
            horizontalArrangement = Arrangement.spacedBy(2.dp)
        ) {
            listOf("chart" to "行情", "technical" to "技术", "company" to "公司", "financials" to "财务").forEach { (key, label) ->
                TextButton(
                    onClick = { activePanel = key },
                    modifier = Modifier.weight(1f),
                    contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 2.dp, vertical = 4.dp)
                ) {
                    Text(label, color = if (activePanel == key) Cyan else TextMuted, fontSize = 12.sp, fontWeight = if (activePanel == key) FontWeight.Bold else FontWeight.Normal)
                }
            }
        }

        when (activePanel) {
            "chart" -> LazyColumn(
                Modifier.fillMaxSize(),
                contentPadding = androidx.compose.foundation.layout.PaddingValues(12.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                item {
                    Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(16.dp)) {
                        Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                            Row(verticalAlignment = Alignment.Bottom) {
                                Text(if (displayPrice > 0) formatPrice(displayPrice) else "—", color = TextMain, fontSize = 32.sp, fontWeight = FontWeight.Bold)
                                Spacer(Modifier.width(9.dp))
                                quote.changePct?.let {
                                    Text(
                                        (if (it >= 0) "+" else "") + String.format(Locale.US, "%.2f%%", it),
                                        color = if (it >= 0) Up else Down, fontSize = 14.sp,
                                        modifier = Modifier.padding(bottom = 5.dp)
                                    )
                                }
                            }
                            Text("${quote.currency} · ${quote.exchange} · ${quote.name}", color = TextMuted, fontSize = 11.sp)
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                MarketMetric("今开", dayOpen)
                                MarketMetric("最高", dayHigh)
                                MarketMetric("最低", dayLow)
                                MarketMetric("昨收", previousClose)
                            }
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                MarketMetric("买一", bestBid)
                                MarketMetric("卖一", bestAsk)
                                MarketMetric("成交量", snapshotQuote?.doubleOrNull("volume"), compact = true)
                                MarketMetric("均量", snapshotQuote?.doubleOrNull("average_volume"), compact = true)
                            }
                            Text(
                                "行情来源 ${snapshotQuote?.string("source")?.ifBlank { quote.source } ?: quote.source.ifBlank { "—" }} · 观察 ${shortTime(snapshotQuote?.string("observed_at") ?: quote.observedAt)}",
                                color = TextMuted, fontSize = 9.sp
                            )
                        }
                    }
                }
                item {
                    Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(16.dp)) {
                        Column(Modifier.padding(11.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                                Text("价格走势 · OHLC", color = TextMain, fontWeight = FontWeight.Bold, fontSize = 13.sp)
                                Row(horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                                    listOf("candle" to "K线", "line" to "分时线").forEach { (key, label) ->
                                        TextButton(
                                            onClick = { chartStyle = key },
                                            contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 7.dp, vertical = 0.dp)
                                        ) { Text(label, color = if (chartStyle == key) Cyan else TextMuted, fontSize = 10.sp) }
                                    }
                                }
                            }
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                                listOf("1m", "5m", "15m", "1h", "1d", "1w").forEach { value ->
                                    TextButton(
                                        onClick = { interval = value },
                                        modifier = Modifier.weight(1f),
                                        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 0.dp, vertical = 0.dp)
                                    ) { Text(value, color = if (interval == value) Cyan else TextMuted, fontSize = 10.sp) }
                                }
                            }
                            when {
                                loading -> Box(Modifier.fillMaxWidth().height(270.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator(color = Cyan) }
                                candles.size < 2 -> Box(Modifier.fillMaxWidth().height(270.dp), contentAlignment = Alignment.Center) {
                                    Text(error ?: "暂无 K 线数据", color = TextMuted, fontSize = 12.sp)
                                }
                                else -> {
                                    val selected = if (selectedCandle in candles.indices) candles[selectedCandle] else candles.last()
                                    Text(
                                        "${shortTime(selected.time)}  开 ${formatPrice(selected.open)}  高 ${formatPrice(selected.high)}  低 ${formatPrice(selected.low)}  收 ${formatPrice(selected.close)}  量 ${formatCompact(selected.volume)}",
                                        color = TextMuted, fontSize = 9.sp, maxLines = 2
                                    )
                                    FinancialChart(
                                        candles = candles,
                                        style = chartStyle,
                                        selectedIndex = selectedCandle,
                                        onSelect = { selectedCandle = it },
                                        modifier = Modifier.fillMaxWidth().height(245.dp)
                                    )
                                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                        LegendDot(Up, "上涨")
                                        LegendDot(Down, "下跌")
                                        LegendDot(Cyan, "MA5")
                                        LegendDot(Color(0xFFFFC857), "MA20")
                                        LegendDot(TextMuted, "成交量")
                                    }
                                }
                            }
                        }
                    }
                }
                item {
                    Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(16.dp)) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("盘口摘要", color = TextMain, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                Column {
                                    Text("最佳买价", color = TextMuted, fontSize = 10.sp)
                                    Text(bestBid?.let { formatPrice(it) } ?: "暂无", color = Up, fontWeight = FontWeight.Bold)
                                }
                                Column(horizontalAlignment = Alignment.End) {
                                    Text("最佳卖价", color = TextMuted, fontSize = 10.sp)
                                    Text(bestAsk?.let { formatPrice(it) } ?: "暂无", color = Down, fontWeight = FontWeight.Bold)
                                }
                            }
                            Text(
                                depth?.string("note") ?: "当前数据源未提供完整 Level 2 逐档委托簿；不展示绘制的假盘口。",
                                color = TextMuted, fontSize = 10.sp
                            )
                            Text("52 周区间：${snapshotQuote?.doubleOrNull("fifty_two_week_low")?.let { formatPrice(it) } ?: "—"} — ${snapshotQuote?.doubleOrNull("fifty_two_week_high")?.let { formatPrice(it) } ?: "—"}", color = TextMuted, fontSize = 10.sp)
                        }
                    }
                }
                item {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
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
                item { EmptyCard("模拟交易 · 市价单按可用报价参考价撮合；限价单仅存储，不会自动追价。行情不构成投资建议。") }
            }
            "technical" -> LazyColumn(
                Modifier.fillMaxSize(),
                contentPadding = androidx.compose.foundation.layout.PaddingValues(12.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                item {
                    Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(16.dp)) {
                        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("技术指标", color = TextMain, fontWeight = FontWeight.Bold)
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                                listOf("sma", "ema", "rsi", "macd", "bbands", "atr").forEach { key ->
                                    TextButton(
                                        onClick = { indicator = key },
                                        modifier = Modifier.weight(1f),
                                        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 0.dp)
                                    ) { Text(key.uppercase(), color = if (indicator == key) Cyan else TextMuted, fontSize = 9.sp) }
                                }
                            }
                            Text("指标来自供应商计算序列；可用性取决于 API 套餐。趋势指标不构成买卖信号。", color = TextMuted, fontSize = 10.sp)
                        }
                    }
                }
                item {
                    if (indicatorLoading) Box(Modifier.fillMaxWidth().height(150.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator(color = Cyan) }
                    else IndicatorResultCard(indicatorData, indicator)
                }
                item { LocalTechnicalSummary(candles) }
            }
            "company" -> LazyColumn(
                Modifier.fillMaxSize(),
                contentPadding = androidx.compose.foundation.layout.PaddingValues(12.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                item { if (companyLoading) Box(Modifier.fillMaxWidth().height(120.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator(color = Cyan) } }
                item { JsonDataCard("公司概况", companyProfile, "profile") }
                item { JsonDataCard("估值与经营指标", companyStatistics, "statistics") }
            }
            else -> LazyColumn(
                Modifier.fillMaxSize(),
                contentPadding = androidx.compose.foundation.layout.PaddingValues(12.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                item {
                    Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(16.dp)) {
                        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text("财务报表", color = TextMain, fontWeight = FontWeight.Bold)
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                                listOf("income_statement" to "利润表", "balance_sheet" to "资产负债", "cash_flow" to "现金流", "dividends" to "分红", "earnings" to "盈利").forEach { (key, label) ->
                                    TextButton(
                                        onClick = { financialType = key },
                                        modifier = Modifier.weight(1f),
                                        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 0.dp)
                                    ) { Text(label, color = if (financialType == key) Cyan else TextMuted, fontSize = 9.sp) }
                                }
                            }
                            if (financialType in listOf("income_statement", "balance_sheet", "cash_flow")) {
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    listOf("quarterly" to "季度", "annual" to "年度").forEach { (key, label) ->
                                        TextButton(onClick = { financialPeriod = key }) {
                                            Text(label, color = if (financialPeriod == key) Cyan else TextMuted, fontSize = 10.sp)
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                item {
                    if (financialLoading) Box(Modifier.fillMaxWidth().height(150.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator(color = Cyan) }
                    else JsonDataCard("报表明细", financialData, financialType)
                }
            }
        }
    }

    val side = orderSide
    if (side != null) {
        OrderDialog(
            quote = quote.copy(price = displayPrice),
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
                        withContext(Dispatchers.IO) { api.placeOrder(auth, body) }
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
private fun MarketMetric(label: String, value: Double?, compact: Boolean = false) {
    Column(horizontalAlignment = Alignment.Start) {
        Text(label, color = TextMuted, fontSize = 9.sp)
        Text(value?.let { if (compact) formatCompact(it) else formatPrice(it) } ?: "—", color = TextMain, fontSize = 10.sp, fontWeight = FontWeight.Medium)
    }
}

@Composable
private fun LegendDot(color: Color, label: String) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Box(Modifier.size(6.dp).background(color, RoundedCornerShape(50)))
        Text(label, color = TextMuted, fontSize = 9.sp)
    }
}

@Composable
private fun FinancialChart(
    candles: List<Candle>,
    style: String,
    selectedIndex: Int,
    onSelect: (Int) -> Unit,
    modifier: Modifier = Modifier
) {
    val visibleCount = minOf(candles.size, 110)
    val start = candles.size - visibleCount
    val visible = candles.takeLast(visibleCount)
    val moving5 = movingAverage(candles.map { it.close }, 5).takeLast(visibleCount)
    val moving20 = movingAverage(candles.map { it.close }, 20).takeLast(visibleCount)
    Canvas(modifier.pointerInput(candles.size, visibleCount) {
        detectTapGestures { point ->
            val left = 7.dp.toPx()
            val right = size.width - 7.dp.toPx()
            val step = (right - left) / visibleCount.coerceAtLeast(1)
            val local = (((point.x - left) / step).toInt()).coerceIn(0, visibleCount - 1)
            onSelect(start + local)
        }
    }) {
        if (visible.isEmpty()) return@Canvas
        val left = 7.dp.toPx()
        val right = size.width - 7.dp.toPx()
        val top = 8.dp.toPx()
        val priceBottom = size.height * 0.71f
        val volumeTop = size.height * 0.78f
        val bottom = size.height - 5.dp.toPx()
        val high = visible.maxOf { it.high }
        val low = visible.minOf { it.low }
        val span = (high - low).coerceAtLeast(0.000001)
        val maxVolume = visible.maxOf { it.volume }.coerceAtLeast(1.0)
        val step = (right - left) / visible.size.coerceAtLeast(1)
        val bodyWidth = (step * 0.58f).coerceAtLeast(1.5f)
        fun priceY(value: Double) = priceBottom - ((value - low) / span).toFloat() * (priceBottom - top)
        for (row in 0..4) {
            val y = top + (priceBottom - top) * row / 4f
            drawLine(TextMuted.copy(alpha = 0.17f), Offset(left, y), Offset(right, y), 0.7.dp.toPx())
        }
        if (style == "line") {
            val path = Path()
            visible.forEachIndexed { index, candle ->
                val x = left + step * (index + 0.5f)
                val y = priceY(candle.close)
                if (index == 0) path.moveTo(x, y) else path.lineTo(x, y)
            }
            drawPath(path, Cyan, style = Stroke(width = 2.dp.toPx()))
        } else {
            visible.forEachIndexed { index, candle ->
                val x = left + step * (index + 0.5f)
                val color = if (candle.close >= candle.open) Up else Down
                drawLine(color, Offset(x, priceY(candle.high)), Offset(x, priceY(candle.low)), 1.dp.toPx())
                val openY = priceY(candle.open)
                val closeY = priceY(candle.close)
                val bodyTop = minOf(openY, closeY)
                val bodyHeight = maxOf(abs(closeY - openY), 1.5f.dp.toPx())
                drawRect(color, Offset(x - bodyWidth / 2f, bodyTop), androidx.compose.ui.geometry.Size(bodyWidth, bodyHeight))
            }
        }
        // Moving averages use only the downloaded OHLC closes.
        listOf(moving5 to Cyan, moving20 to Warn).forEach { (series, color) ->
            val path = Path()
            var started = false
            series.forEachIndexed { index, value ->
                if (value != null) {
                    val x = left + step * (index + 0.5f)
                    val y = priceY(value)
                    if (!started) { path.moveTo(x, y); started = true } else path.lineTo(x, y)
                } else started = false
            }
            drawPath(path, color.copy(alpha = 0.9f), style = Stroke(width = 1.1.dp.toPx()))
        }
        visible.forEachIndexed { index, candle ->
            val x = left + step * (index + 0.5f)
            val color = if (candle.close >= candle.open) Up else Down
            val volumeHeight = (candle.volume / maxVolume).toFloat() * (bottom - volumeTop)
            drawRect(color.copy(alpha = 0.55f), Offset(x - bodyWidth / 2f, bottom - volumeHeight), androidx.compose.ui.geometry.Size(bodyWidth, volumeHeight))
        }
        drawLine(TextMuted.copy(alpha = 0.3f), Offset(left, volumeTop), Offset(right, volumeTop), 0.8.dp.toPx())
        if (selectedIndex in candles.indices && selectedIndex >= start) {
            val local = selectedIndex - start
            val selected = visible[local]
            val x = left + step * (local + 0.5f)
            drawLine(Cyan.copy(alpha = 0.55f), Offset(x, top), Offset(x, bottom), 0.8.dp.toPx())
            drawCircle(Cyan, radius = 3.dp.toPx(), center = Offset(x, priceY(selected.close)))
        }
    }
}

private fun movingAverage(values: List<Double>, period: Int): List<Double?> {
    if (period <= 0) return values.map { null }
    return values.indices.map { index ->
        if (index + 1 < period) null
        else values.subList(index + 1 - period, index + 1).average()
    }
}

@Composable
private fun LocalTechnicalSummary(candles: List<Candle>) {
    val closes = candles.map { it.close }
    val last = closes.lastOrNull()
    val previous = closes.getOrNull(closes.lastIndex - 1)
    val sma5 = movingAverage(closes, 5).lastOrNull()
    val sma20 = movingAverage(closes, 20).lastOrNull()
    val change = if (last != null && previous != null && previous != 0.0) (last - previous) / previous * 100 else null
    val gains = closes.zipWithNext { a, b -> max(b - a, 0.0) }
    val losses = closes.zipWithNext { a, b -> max(a - b, 0.0) }
    val avgGain = gains.takeLast(14).average()
    val avgLoss = losses.takeLast(14).average()
    val rsi = when {
        closes.size < 15 -> null
        avgLoss == 0.0 -> 100.0
        else -> 100.0 - (100.0 / (1.0 + avgGain / avgLoss))
    }
    Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(16.dp)) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("本地技术摘要", color = TextMain, fontWeight = FontWeight.Bold, fontSize = 13.sp)
            Text("根据当前下载的 OHLC 收盘序列计算；短样本 RSI 为简化展示值，并非供应商独立研究评级。", color = TextMuted, fontSize = 9.sp)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                MarketMetric("MA5", sma5)
                MarketMetric("MA20", sma20)
                MarketMetric("RSI 14", rsi)
                MarketMetric("区间变化", change)
            }
        }
    }
}

@Composable
private fun IndicatorResultCard(root: JsonObject?, indicator: String) {
    val items = root?.getAsJsonArray("items")
    val available = root?.get("available")?.asBoolean ?: false
    val rows = items?.mapNotNull { element -> if (element.isJsonObject) element.asJsonObject else null } ?: emptyList()
    Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(16.dp)) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
            Text("${indicator.uppercase()} 指标序列", color = TextMain, fontWeight = FontWeight.Bold, fontSize = 13.sp)
            if (!available || rows.isEmpty()) {
                Text(root?.string("provider_error") ?: root?.string("note") ?: "当前套餐或市场不支持此项指标。", color = TextMuted, fontSize = 11.sp)
            } else {
                IndicatorMiniChart(rows)
                rows.takeLast(24).forEach { row ->
                    val values = row.entrySet().filter { it.key != "time" }.map { it.key to it.value.toString().trim('"') }
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(row.string("time").take(16), color = TextMuted, fontSize = 9.sp)
                        Text(values.joinToString(" · ") { "${it.first}: ${it.second}" }, color = TextMain, fontSize = 9.sp, maxLines = 2)
                    }
                }
            }
            Text("数据源：${root?.string("source") ?: "Twelve Data"} · 状态 ${root?.string("data_status") ?: "unavailable"}", color = TextMuted, fontSize = 9.sp)
        }
    }
}

@Composable
private fun IndicatorMiniChart(rows: List<JsonObject>) {
    val numericKeys = remember(rows) {
        rows.firstOrNull()?.entrySet()?.filter { (key, value) ->
            key != "time" && !value.isJsonNull && runCatching { value.asDouble }.isSuccess
        }?.map { it.key } ?: emptyList()
    }
    val key = numericKeys.firstOrNull()
    val values = remember(rows, key) { if (key == null) emptyList() else rows.mapNotNull { it.doubleOrNull(key) } }
    if (values.size < 2) {
        Text("该指标返回点数不足，暂不绘制曲线。", color = TextMuted, fontSize = 10.sp)
        return
    }
    val minValue = values.minOrNull() ?: 0.0
    val maxValue = values.maxOrNull() ?: 0.0
    val range = max(maxValue - minValue, 0.000001)
    Canvas(Modifier.fillMaxWidth().height(112.dp)) {
        val left = 5.dp.toPx()
        val right = size.width - 5.dp.toPx()
        val top = 8.dp.toPx()
        val bottom = size.height - 8.dp.toPx()
        for (line in 0..3) {
            val y = top + (bottom - top) * line / 3f
            drawLine(TextMuted.copy(alpha = 0.17f), Offset(left, y), Offset(right, y), 0.7.dp.toPx())
        }
        val path = Path()
        val step = (right - left) / (values.size - 1).coerceAtLeast(1)
        values.forEachIndexed { index, value ->
            val x = left + index * step
            val y = bottom - ((value - minValue) / range).toFloat() * (bottom - top)
            if (index == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        drawPath(path, Cyan, style = Stroke(width = 2.dp.toPx()))
        val lastY = bottom - ((values.last() - minValue) / range).toFloat() * (bottom - top)
        drawCircle(Cyan, radius = 3.dp.toPx(), center = Offset(right, lastY))
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(key ?: "指标", color = TextMuted, fontSize = 9.sp)
        Text("最新 ${String.format(Locale.US, "%.4f", values.last())}", color = Cyan, fontSize = 9.sp, fontWeight = FontWeight.Bold)
        Text("区间 ${String.format(Locale.US, "%.4f", minValue)}—${String.format(Locale.US, "%.4f", maxValue)}", color = TextMuted, fontSize = 9.sp)
    }
}

@Composable
private fun JsonDataCard(title: String, root: JsonObject?, dataset: String) {
    Card(colors = CardDefaults.cardColors(containerColor = Panel), shape = RoundedCornerShape(16.dp)) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
            Text(title, color = TextMain, fontWeight = FontWeight.Bold, fontSize = 13.sp)
            if (root == null) {
                Text("尚未请求数据。", color = TextMuted, fontSize = 11.sp)
                return@Column
            }
            if (root.get("available")?.asBoolean == false) {
                Text(root.string("provider_error").ifBlank { root.string("note").ifBlank { "当前套餐或证券覆盖未提供该数据。" } }, color = TextMuted, fontSize = 11.sp)
                return@Column
            }
            val data = root.get("data")
            val records = when {
                data == null || data.isJsonNull -> emptyList()
                data.isJsonArray -> data.asJsonArray.mapNotNull { el -> if (el.isJsonObject) el.asJsonObject else null }
                data.isJsonObject -> listOf(data.asJsonObject)
                else -> emptyList()
            }
            if (records.isEmpty()) {
                val excluded = setOf("available", "observed_at", "meta", "source", "data_status", "note", "dataset", "symbol", "exchange_code", "period")
                val profile = root.entrySet().filter { it.key !in excluded }
                if (profile.isEmpty()) Text("该证券没有返回此项数据。", color = TextMuted, fontSize = 11.sp)
                else profile.take(20).forEach { (key, value) ->
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(key.replace('_', ' '), color = TextMuted, fontSize = 10.sp)
                        Text(value.toString().trim('"'), color = TextMain, fontSize = 10.sp)
                    }
                }
            } else {
                records.take(6).forEachIndexed { index, row ->
                    if (index > 0) Spacer(Modifier.height(1.dp).fillMaxWidth().background(TextMuted.copy(alpha = 0.15f)))
                    Text(row.string("fiscal_date").ifBlank { row.string("date").ifBlank { row.string("quarter").ifBlank { "记录 ${index + 1}" } } }, color = Cyan, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                    row.entrySet().filter { it.key !in setOf("fiscal_date", "date", "quarter") }.take(18).forEach { (key, value) ->
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            Text(key.replace('_', ' '), color = TextMuted, fontSize = 9.sp, modifier = Modifier.weight(1f))
                            Text(value.toString().trim('"'), color = TextMain, fontSize = 9.sp, maxLines = 2)
                        }
                    }
                }
            }
            Text("来源 ${root.string("source").ifBlank { "Twelve Data" }} · ${root.string("data_status").ifBlank { "reference" }} · ${shortTime(root.string("observed_at"))}", color = TextMuted, fontSize = 9.sp)
        }
    }
}

private fun formatCompact(value: Double): String = when {
    abs(value) >= 1_000_000_000 -> String.format(Locale.US, "%.2fB", value / 1_000_000_000)
    abs(value) >= 1_000_000 -> String.format(Locale.US, "%.2fM", value / 1_000_000)
    abs(value) >= 10_000 -> String.format(Locale.US, "%.1fK", value / 1_000)
    else -> String.format(Locale.US, "%.0f", value)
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
    val delayed = quotes.count { it.status == "delayed" || it.status == "end_of_day" }
    val unverified = quotes.count { it.status == "unverified" }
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
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text("未验证行情", color = TextMuted, fontSize = 12.sp)
                        Text("$unverified 个", color = TextMuted)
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
        item { Text("Global Stock Simulator v1.2.0 · 原生 Android", color = TextMuted, fontSize = 10.sp, modifier = Modifier.padding(top = 8.dp)) }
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
    "end_of_day" -> "收盘"
    "unverified" -> "未验证"
    "stale" -> "已过期"
    "demo" -> "演示"
    "unavailable" -> "无行情"
    else -> status
}
private fun statusColor(status: String): Color = when (status) {
    "real_time" -> Up
    "delayed", "end_of_day" -> Warn
    "demo" -> Down
    else -> TextMuted
}
private fun dataStatusSummary(quotes: List<Quote>): String {
    val live = quotes.count { it.status == "real_time" }
    val delayed = quotes.count { it.status == "delayed" || it.status == "end_of_day" }
    val unverified = quotes.count { it.status == "unverified" }
    val demo = quotes.count { it.status == "demo" }
    return "实时 $live · 延迟 $delayed · 未验证 $unverified · 演示 $demo"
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
