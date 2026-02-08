import os
import requests
import wikipedia
import yfinance as yf
import pandas as pd
import matplotlib.pyplot as plt
import qrcode
from gnews import GNews
from langdetect import detect, detect_langs
from PyPDF2 import PdfReader
from youtubesearchpython import VideosSearch
from faker import Faker
from ddgs import DDGS
from bs4 import BeautifulSoup
from typing import Dict, Any, Optional, List, Callable
from tool_models import BaseTool, ToolResult
from deep_translator import GoogleTranslator
from docx import Document
from fpdf import FPDF

class NewsTool(BaseTool):
    """Tool for fetching news using GNews."""
    
    @property
    def name(self) -> str:
        return "news_search"
    
    @property
    def description(self) -> str:
        return "Search for latest news. Parameters: query (str), max_results (int, default 5), lang (str, default 'en')"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        query = params.get("query")
        if not query:
            return ToolResult(success=False, output="", error="Query is required")
        
        max_results = params.get("max_results", 5)
        lang = params.get("lang", "en")
        
        try:
            google_news = GNews(language=lang, max_results=max_results)
            results = google_news.get_news(query)
            
            if not results:
                return ToolResult(success=True, output="No news found.")
            
            formatted = []
            for r in results:
                formatted.append(f"Title: {r['title']}\nPublished: {r['published date']}\nLink: {r['url']}\nSource: {r['publisher']['title']}\n")
            
            return ToolResult(success=True, output="\n---\n".join(formatted))
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class QRCodeTool(BaseTool):
    """Tool for generating QR codes."""
    
    @property
    def name(self) -> str:
        return "generate_qr"
    
    @property
    def description(self) -> str:
        return "Generate a QR code image. Parameters: data (str), filename (str)"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        data = params.get("data")
        filename = params.get("filename", "qrcode.png")
        
        if not data:
            return ToolResult(success=False, output="", error="Data is required")
        
        try:
            sandbox_path = os.path.join(os.getcwd(), "Sentinel_Sandbox", filename)
            os.makedirs(os.path.dirname(sandbox_path), exist_ok=True)
            
            img = qrcode.make(data)
            img.save(sandbox_path)
            
            return ToolResult(success=True, output=f"QR code saved to: {sandbox_path}")
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class LanguageDetectionTool(BaseTool):
    """Tool for detecting language of text."""
    
    @property
    def name(self) -> str:
        return "detect_language"
    
    @property
    def description(self) -> str:
        return "Detect the language of a given text. Parameters: text (str)"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        text = params.get("text")
        if not text:
            return ToolResult(success=False, output="", error="Text is required")
        
        try:
            lang = detect(text)
            probs = detect_langs(text)
            return ToolResult(success=True, output=f"Detected language: {lang}", metadata={"probabilities": [str(p) for p in probs]})
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class PDFReaderTool(BaseTool):
    """Tool for reading text from PDF files."""
    
    @property
    def name(self) -> str:
        return "read_pdf"
    
    @property
    def description(self) -> str:
        return "Extract text from a PDF file. Parameters: path (str)"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        path = params.get("path")
        if not path:
            return ToolResult(success=False, output="", error="Path is required")
        
        try:
            reader = PdfReader(path)
            text = ""
            for page in reader.pages:
                text += page.extract_text() + "\n"
            
            return ToolResult(success=True, output=text[:20000]) # Limit to 20k chars
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class DataPlotTool(BaseTool):
    """Tool for creating simple plots from data."""
    
    @property
    def name(self) -> str:
        return "plot_data"
    
    @property
    def description(self) -> str:
        return "Create a simple plot (line, bar, scatter). Parameters: type (str), x (list), y (list), title (str), filename (str)"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        plot_type = params.get("type", "line").lower()
        x = params.get("x")
        y = params.get("y")
        title = params.get("title", "Data Plot")
        filename = params.get("filename", "plot.png")
        
        if not x or not y:
            return ToolResult(success=False, output="", error="X and Y data are required")
        
        try:
            sandbox_path = os.path.join(os.getcwd(), "Sentinel_Sandbox", filename)
            os.makedirs(os.path.dirname(sandbox_path), exist_ok=True)
            
            plt.figure(figsize=(10, 6))
            if plot_type == "bar":
                plt.bar(x, y)
            elif plot_type == "scatter":
                plt.scatter(x, y)
            else:
                plt.plot(x, y)
                
            plt.title(title)
            plt.grid(True)
            plt.savefig(sandbox_path)
            plt.close()
            
            return ToolResult(success=True, output=f"Plot saved to: {sandbox_path}")
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class YouTubeTool(BaseTool):
    """Tool for searching YouTube videos."""
    
    @property
    def name(self) -> str:
        return "youtube_search"
    
    @property
    def description(self) -> str:
        return "Search for YouTube videos. Parameters: query (str), max_results (int, default 5)"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        query = params.get("query")
        if not query:
            return ToolResult(success=False, output="", error="Query is required")
        
        max_results = params.get("max_results", 5)
        
        try:
            videos_search = VideosSearch(query, limit=max_results)
            results = videos_search.result()
            
            if not results or not results.get("result"):
                return ToolResult(success=True, output="No videos found.")
            
            formatted = []
            for v in results["result"]:
                formatted.append(f"Title: {v['title']}\nDuration: {v['duration']}\nViews: {v['viewCount']['short']}\nLink: {v['link']}\nChannel: {v['channel']['name']}\n")
            
            return ToolResult(success=True, output="\n---\n".join(formatted))
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class FakeDataTool(BaseTool):
    """Tool for generating fake data."""
    
    @property
    def name(self) -> str:
        return "generate_fake_data"
    
    @property
    def description(self) -> str:
        return "Generate fake data (names, addresses, emails, etc.). Parameters: type (str, e.g., 'name', 'address', 'email', 'profile'), count (int, default 1)"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        data_type = params.get("type", "name")
        count = params.get("count", 1)
        fake = Faker()
        
        try:
            results = []
            for _ in range(count):
                if data_type == "name":
                    results.append(fake.name())
                elif data_type == "address":
                    results.append(fake.address())
                elif data_type == "email":
                    results.append(fake.email())
                elif data_type == "profile":
                    results.append(str(fake.profile()))
                else:
                    # Try to call the method dynamically if it exists
                    if hasattr(fake, data_type):
                        results.append(str(getattr(fake, data_type)()))
                    else:
                        return ToolResult(success=False, output="", error=f"Unknown data type: {data_type}")
            
            return ToolResult(success=True, output="\n".join(results))
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class TranslationTool(BaseTool):
    """Tool for free translation using Deep Translator (Google)."""
    
    @property
    def name(self) -> str:
        return "translate"
    
    @property
    def description(self) -> str:
        return "Translate text between languages. Parameters: text (str), target_lang (str), source_lang (str, default 'auto')"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        text = params.get("text")
        target = params.get("target_lang")
        source = params.get("source_lang", "auto")
        
        if not text or not target:
            return ToolResult(success=False, output="", error="Text and target_lang are required")
        
        try:
            translated = GoogleTranslator(source=source, target=target).translate(text)
            return ToolResult(success=True, output=translated)
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class StockTool(BaseTool):
    """Tool for free stock market data using yfinance."""
    
    @property
    def name(self) -> str:
        return "stock_info"
    
    @property
    def description(self) -> str:
        return "Get stock market information for a ticker. Parameters: ticker (str)"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        ticker = params.get("ticker")
        if not ticker:
            return ToolResult(success=False, output="", error="Ticker is required")
        
        try:
            stock = yf.Ticker(ticker)
            info = stock.info
            
            summary = f"Stock: {info.get('longName', ticker)}\n"
            summary += f"Price: {info.get('currentPrice', 'N/A')} {info.get('currency', '')}\n"
            summary += f"Market Cap: {info.get('marketCap', 'N/A')}\n"
            summary += f"Summary: {info.get('longBusinessSummary', 'N/A')[:500]}..."
            
            return ToolResult(success=True, output=summary, metadata=info)
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class DocumentGeneratorTool(BaseTool):
    """Tool for generating Word and PDF documents."""
    
    @property
    def name(self) -> str:
        return "generate_document"
    
    @property
    def description(self) -> str:
        return "Generate a Word (.docx) or PDF (.pdf) document. Parameters: type (str: docx/pdf), filename (str), content (str)"
    
    @property
    def requires_confirmation(self) -> bool:
        return True
    
    @property
    def risk_level(self) -> str:
        return "MODERATE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        doc_type = params.get("type", "docx").lower()
        filename = params.get("filename")
        content = params.get("content")
        
        if not filename or not content:
            return ToolResult(success=False, output="", error="Filename and content are required")
        
        # Ensure it goes to sandbox
        sandbox_path = os.path.join(os.getcwd(), "Sentinel_Sandbox", filename)
        os.makedirs(os.path.dirname(sandbox_path), exist_ok=True)
        
        try:
            if doc_type == "docx":
                doc = Document()
                doc.add_paragraph(content)
                doc.save(sandbox_path)
            elif doc_type == "pdf":
                pdf = FPDF()
                pdf.add_page()
                pdf.set_font("Arial", size=12)
                # Multi_cell handles word wrap
                pdf.multi_cell(0, 10, txt=content)
                pdf.output(sandbox_path)
            else:
                return ToolResult(success=False, output="", error=f"Unsupported document type: {doc_type}")
                
            return ToolResult(success=True, output=f"Document saved to: {sandbox_path}")
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class WebSearchTool(BaseTool):
    """Tool for free web search using DuckDuckGo."""
    
    @property
    def name(self) -> str:
        return "web_search"
    
    @property
    def description(self) -> str:
        return "Search the web for information using DuckDuckGo. Parameters: query (str), max_results (int, default 5)"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        query = params.get("query")
        if not query:
            return ToolResult(success=False, output="", error="Query is required")
        
        max_results = params.get("max_results", 5)
        
        try:
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=max_results))
            
            if not results:
                return ToolResult(success=True, output="No results found.")
            
            formatted_results = []
            for r in results:
                formatted_results.append(f"Title: {r['title']}\nLink: {r['href']}\nSnippet: {r['body']}\n")
            
            return ToolResult(
                success=True, 
                output="\n---\n".join(formatted_results),
                metadata={"results_count": len(results)}
            )
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class WikipediaTool(BaseTool):
    """Tool for retrieving information from Wikipedia."""
    
    @property
    def name(self) -> str:
        return "wikipedia"
    
    @property
    def description(self) -> str:
        return "Search Wikipedia for summaries. Parameters: query (str), sentences (int, default 3)"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        query = params.get("query")
        if not query:
            return ToolResult(success=False, output="", error="Query is required")
        
        sentences = params.get("sentences", 3)
        
        try:
            summary = wikipedia.summary(query, sentences=sentences)
            return ToolResult(success=True, output=summary)
        except wikipedia.exceptions.DisambiguationError as e:
            return ToolResult(success=False, output="", error=f"Disambiguation error: {e.options}")
        except wikipedia.exceptions.PageError:
            return ToolResult(success=False, output="", error="Page not found")
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class WeatherTool(BaseTool):
    """Tool for free weather information via wttr.in."""
    
    @property
    def name(self) -> str:
        return "weather"
    
    @property
    def description(self) -> str:
        return "Get weather information for a location. Parameters: location (str)"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        location = params.get("location")
        if not location:
            return ToolResult(success=False, output="", error="Location is required")
        
        try:
            # wttr.in format: ?format=3 gives a one-liner
            # ?format=4 gives more info
            response = requests.get(f"https://wttr.in/{location}?format=4")
            response.raise_for_status()
            return ToolResult(success=True, output=response.text)
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class WebScraperTool(BaseTool):
    """Tool for extracting text content from a URL."""
    
    @property
    def name(self) -> str:
        return "web_scrape"
    
    @property
    def description(self) -> str:
        return "Extract text content from a URL. Parameters: url (str)"
    
    @property
    def requires_confirmation(self) -> bool:
        return True
    
    @property
    def risk_level(self) -> str:
        return "MODERATE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        url = params.get("url")
        if not url:
            return ToolResult(success=False, output="", error="URL is required")
        
        try:
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            
            # Get text
            text = soup.get_text()
            
            # Break into lines and remove leading and trailing whitespace
            lines = (line.strip() for line in text.splitlines())
            # Break multi-headlines into a line each
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            # Drop blank lines
            text = '\n'.join(chunk for chunk in chunks if chunk)
            
            return ToolResult(success=True, output=text[:10000]) # Limit to 10k chars
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))

class CurrencyConverterTool(BaseTool):
    """Tool for free currency conversion via frankfurter.app."""
    
    @property
    def name(self) -> str:
        return "currency_convert"
    
    @property
    def description(self) -> str:
        return "Convert currency using Frankfurter API. Parameters: amount (float), from_curr (str), to_curr (str)"
    
    @property
    def requires_confirmation(self) -> bool:
        return False
    
    @property
    def risk_level(self) -> str:
        return "SAFE"
    
    def execute(self, params: Dict[str, Any], output_callback: Optional[Callable] = None) -> ToolResult:
        amount = params.get("amount")
        from_curr = params.get("from_curr", "USD").upper()
        to_curr = params.get("to_curr", "EUR").upper()
        
        if amount is None:
            return ToolResult(success=False, output="", error="Amount is required")
        
        try:
            url = f"https://api.frankfurter.app/latest?amount={amount}&from={from_curr}&to={to_curr}"
            response = requests.get(url)
            response.raise_for_status()
            data = response.json()
            
            converted_amount = data['rates'][to_curr]
            return ToolResult(
                success=True, 
                output=f"{amount} {from_curr} = {converted_amount} {to_curr}",
                metadata=data
            )
        except Exception as e:
            return ToolResult(success=False, output="", error=str(e))
