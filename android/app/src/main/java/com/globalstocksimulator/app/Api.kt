package com.globalstocksimulator.app

import com.google.gson.JsonArray
import com.google.gson.JsonElement
import com.google.gson.JsonObject
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

data class Quote(
    val symbol: String,
    val name: String,
    val exchange: String,
    val currency: String,
    val price: Double,
    val changePct: Double?,
    val status: String,
    val source: String,
    val observedAt: String
)

data class Instrument(val symbol: String, val name: String, val exchange: String, val currency: String)

data class Candle(val time: String, val open: Double, val high: Double, val low: Double, val close: Double, val volume: Double = 0.0)

data class NewsItem(
    val id: Int,
    val title: String,
    val summary: String,
    val source: String,
    val url: String,
    val publishedAt: String
)

data class Position(
    val symbol: String,
    val name: String,
    val quantity: Int,
    val avgCostMinor: Long,
    val price: Double?,
    val status: String
)

data class OrderItem(
    val id: Int,
    val symbol: String,
    val side: String,
    val quantity: Int,
    val orderType: String,
    val status: String,
    val price: String
)

data class Portfolio(val cashMinor: Long, val positions: List<Position>)

data class Me(val email: String, val role: String, val cashMinor: Long)

interface GssApi {
    @POST("auth/login")
    suspend fun login(@Body body: JsonObject): JsonObject

    @POST("auth/register")
    suspend fun register(@Body body: JsonObject): JsonObject

    @GET("me")
    suspend fun me(@Header("Authorization") auth: String): JsonObject

    @GET("markets/quotes")
    suspend fun quotes(@Header("Authorization") auth: String): JsonObject

    @GET("markets/instruments")
    suspend fun instruments(@Header("Authorization") auth: String, @Query("limit") limit: Int = 200): JsonObject

    @GET("markets/search")
    suspend fun searchCatalog(
        @Header("Authorization") auth: String,
        @Query("q") query: String,
        @Query("limit") limit: Int = 30
    ): JsonObject

    @POST("markets/instruments/import")
    suspend fun importInstrument(
        @Header("Authorization") auth: String,
        @Body body: JsonObject
    ): JsonObject

    @GET("markets/candles")
    suspend fun candles(
        @Header("Authorization") auth: String,
        @Query("symbol") symbol: String,
        @Query("interval") interval: String = "1d",
        @Query("exchange") exchange: String? = null
    ): JsonObject

    @GET("markets/snapshot")
    suspend fun snapshot(
        @Header("Authorization") auth: String,
        @Query("symbol") symbol: String,
        @Query("exchange") exchange: String
    ): JsonObject

    @GET("markets/depth")
    suspend fun depth(
        @Header("Authorization") auth: String,
        @Query("symbol") symbol: String,
        @Query("exchange") exchange: String
    ): JsonObject

    @GET("markets/technicals")
    suspend fun technicals(
        @Header("Authorization") auth: String,
        @Query("symbol") symbol: String,
        @Query("exchange") exchange: String,
        @Query("interval") interval: String = "1d",
        @Query("indicator") indicator: String = "rsi",
        @Query("period") period: Int = 14
    ): JsonObject

    @GET("markets/fundamentals")
    suspend fun fundamentals(
        @Header("Authorization") auth: String,
        @Query("symbol") symbol: String,
        @Query("exchange") exchange: String,
        @Query("type") type: String = "profile",
        @Query("period") period: String = "quarterly",
        @Query("limit") limit: Int = 8
    ): JsonObject

    @GET("markets/movers")
    suspend fun movers(
        @Header("Authorization") auth: String,
        @Query("direction") direction: String = "gainers",
        @Query("limit") limit: Int = 20
    ): JsonObject

    @GET("news/articles")
    suspend fun news(@Header("Authorization") auth: String, @Query("limit") limit: Int = 80): JsonObject

    @GET("news/article/{id}")
    suspend fun newsArticle(@Header("Authorization") auth: String, @Path("id") id: Int): JsonObject

    @GET("trading/portfolio")
    suspend fun portfolio(@Header("Authorization") auth: String): JsonObject

    @GET("trading/orders")
    suspend fun orders(@Header("Authorization") auth: String): JsonObject

    @POST("trading/orders")
    suspend fun placeOrder(@Header("Authorization") auth: String, @Body body: JsonObject): JsonObject
}

object ApiFactory {
    fun create(baseUrl: String): GssApi = Retrofit.Builder()
        .baseUrl(baseUrl.trim().trimEnd('/') + "/")
        .addConverterFactory(GsonConverterFactory.create())
        .build()
        .create(GssApi::class.java)
}

fun JsonObject.string(key: String, fallback: String = ""): String {
    val value = get(key)
    return if (value == null || value.isJsonNull) fallback else value.asString
}

fun JsonObject.doubleOrNull(key: String): Double? {
    val value = get(key) ?: return null
    return if (value.isJsonNull) null else runCatching { value.asDouble }.getOrNull()
}

fun JsonObject.long(key: String, fallback: Long = 0L): Long {
    val value = get(key) ?: return fallback
    return if (value.isJsonNull) fallback else runCatching { value.asLong }.getOrElse { fallback }
}

fun JsonObject.int(key: String, fallback: Int = 0): Int {
    val value = get(key) ?: return fallback
    return if (value.isJsonNull) fallback else runCatching { value.asInt }.getOrElse { fallback }
}

fun JsonObject.items(): List<JsonObject> {
    val array: JsonArray = getAsJsonArray("items") ?: return emptyList()
    return array.mapNotNull { it as? JsonObject }
}

fun parseQuotes(root: JsonObject): List<Quote> = root.items().map { item ->
    Quote(
        symbol = item.string("symbol"),
        name = item.string("name"),
        exchange = item.string("exchange_code"),
        currency = item.string("currency"),
        price = item.doubleOrNull("price") ?: 0.0,
        changePct = item.doubleOrNull("change_pct"),
        status = item.string("data_status", "unavailable"),
        source = item.string("source"),
        observedAt = item.string("observed_at")
    )
}

fun parseInstruments(root: JsonObject): List<Instrument> = root.items().map { item ->
    Instrument(
        symbol = item.string("symbol"),
        name = item.string("name"),
        exchange = item.string("exchange_code"),
        currency = item.string("currency")
    )
}

fun parseCandles(root: JsonObject): List<Candle> = root.items().mapNotNull { item ->
    val close = item.doubleOrNull("close") ?: return@mapNotNull null
    Candle(
        time = item.string("time"),
        open = item.doubleOrNull("open") ?: close,
        high = item.doubleOrNull("high") ?: close,
        low = item.doubleOrNull("low") ?: close,
        close = close,
        volume = item.doubleOrNull("volume") ?: 0.0
    )
}

fun parseNews(root: JsonObject): List<NewsItem> = root.items().mapNotNull { item ->
    val title = item.string("title")
    if (title.isBlank()) return@mapNotNull null
    NewsItem(
        id = item.int("id"),
        title = title,
        summary = item.string("summary"),
        source = item.string("source_name").ifBlank { item.string("source") },
        url = item.string("canonical_url"),
        publishedAt = item.string("published_at")
    )
}

fun parseMe(root: JsonObject): Me {
    val user = root.getAsJsonObject("user") ?: JsonObject()
    val account = root.getAsJsonObject("account") ?: JsonObject()
    return Me(user.string("email"), user.string("role"), account.long("cash_minor"))
}

fun parsePortfolio(root: JsonObject): Portfolio {
    val positions = root.getAsJsonArray("positions")?.mapNotNull { element ->
        (element as? JsonObject)?.let { item ->
            Position(
                symbol = item.string("symbol"),
                name = item.string("name"),
                quantity = item.int("quantity"),
                avgCostMinor = item.long("avg_cost_minor"),
                price = item.doubleOrNull("price"),
                status = item.string("data_status")
            )
        }
    } ?: emptyList()
    return Portfolio(root.long("cash_minor"), positions)
}

fun parseOrders(root: JsonObject): List<OrderItem> = root.items().map { item ->
    OrderItem(
        id = item.int("id"),
        symbol = item.string("symbol"),
        side = item.string("side"),
        quantity = item.int("quantity"),
        orderType = item.string("order_type"),
        status = item.string("status"),
        price = item.string("avg_fill_price").ifBlank { item.string("limit_price") }
    )
}

fun parseError(element: JsonElement?): String? {
    val objectValue = element as? JsonObject ?: return null
    return objectValue.string("error").ifBlank { null }
}


fun parseImportedQuote(root: JsonObject): Quote {
    val instrument = root.getAsJsonObject("instrument") ?: JsonObject()
    val refresh = root.getAsJsonObject("quote_refresh") ?: JsonObject()
    val quote = refresh.getAsJsonObject("quote") ?: JsonObject()
    return Quote(
        symbol = instrument.string("symbol"),
        name = instrument.string("name"),
        exchange = instrument.string("exchange_code"),
        currency = instrument.string("currency"),
        price = quote.doubleOrNull("price") ?: 0.0,
        changePct = quote.doubleOrNull("change_pct"),
        status = quote.string("data_status", "unavailable"),
        source = quote.string("source"),
        observedAt = quote.string("observed_at")
    )
}
