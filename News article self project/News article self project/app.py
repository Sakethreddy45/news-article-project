from flask import Flask, render_template, redirect, url_for, request, send_from_directory, jsonify
import feedparser
from newspaper import Article
import os, json, asyncio
import nest_asyncio
from pydantic import BaseModel, Field
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode, LLMConfig
from crawl4ai.extraction_strategy import LLMExtractionStrategy
import re
import requests
from datetime import datetime
import pytz
from flask import Flask, render_template, redirect, url_for, request, session, flash
from functools import wraps


app = Flask(__name__, static_folder='static')
app.secret_key = os.urandom(24)

USERS = {
    "User": "password"  # Replace with actual password
}

# Login required decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'username' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if username in USERS and USERS[username] == password:
            session['username'] = username
            return redirect(url_for('index'))
        else:
            error = 'Invalid username or password'
    
    return render_template('login.html', error=error)

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))


# Store API key securely - consider using environment variables
os.environ['OPENAI_API_KEY'] = os.getenv('OPENAI_API_KEY', 'OPENAI_API_KEY')  # Use environment variable

# Current user details
CURRENT_USER = "kolakondasaiteja"

class SummarySchema(BaseModel):
    """Schema for the summary response"""
    summarized_text: str = Field(
        description="The generated summary of the article"
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "summarized_text": "Summary text here"
                }
            ]
        }
    }

# RSS FEEDS dictionary - Updated with all sources and their descriptions
RSS_SOURCES = {
    "Times of India": {
        "image": "times_of_india.jpg",
        "feeds": {
            "Top Stories": "https://timesofindia.indiatimes.com/rssfeedstopstories.cms",
            "Most Recent Stories": "https://timesofindia.indiatimes.com/rssfeedmostrecent.cms",
            "India": "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms",
            "World": "https://timesofindia.indiatimes.com/rssfeeds/296589292.cms",
            "NRI": "https://timesofindia.indiatimes.com/rssfeeds/7098551.cms",
            "Business": "https://timesofindia.indiatimes.com/rssfeeds/1898055.cms",
            "US": "https://timesofindia.indiatimes.com/rssfeeds_us/72258322.cms",
            "Cricket": "https://timesofindia.indiatimes.com/rssfeeds/54829575.cms",
            "Sports": "https://timesofindia.indiatimes.com/rssfeeds/4719148.cms",
            "Science": "https://timesofindia.indiatimes.com/rssfeeds/-2128672765.cms",
            "Environment": "https://timesofindia.indiatimes.com/rssfeeds/2647163.cms",
            "Tech": "https://timesofindia.indiatimes.com/rssfeeds/66949542.cms",
            "Education": "https://timesofindia.indiatimes.com/rssfeeds/913168846.cms",
            "Entertainment": "https://timesofindia.indiatimes.com/rssfeeds/1081479906.cms",
            "Life & Style": "https://timesofindia.indiatimes.com/rssfeeds/2886704.cms",
            "Auto": "https://timesofindia.indiatimes.com/rssfeeds/74317216.cms"
        }
    },
    "The Tribune": {
        "description": "Indian English-language daily published from Chandigarh",
        "image": "the_tribune.jpg",
        "feeds": {
            "Nation": "https://publish.tribuneindia.com/newscategory/nation/feed/",
            "India": "https://publish.tribuneindia.com/newscategory/india/feed/",
            "World": "https://publish.tribuneindia.com/newscategory/world/feed/",
            "Sports": "https://publish.tribuneindia.com/newscategory/sports/feed/",
            "Business": "https://publish.tribuneindia.com/newscategory/business/feed/",
            "Top News": "https://publish.tribuneindia.com/newscategory/top-headlines/feed/",
            "Entertainment": "https://publish.tribuneindia.com/specials/entertainment/feed/",
            "Jobs & Careers": "https://publish.tribuneindia.com/newscategory/jobscareers/feed/",
            "Health": "https://publish.tribuneindia.com/newscategory/health/feed/",
            "Technology": "https://publish.tribuneindia.com/newscategory/science-technology/feed/"
        }
    },
    "The Hindu": {
        "description": "One of India's most respected newspapers",
        "image": "the_hindu.jpg",
        "feeds": {
            "India": "https://www.thehindu.com/news/national/feeder/default.rss",
            "World": "https://www.thehindu.com/news/international/feeder/default.rss",
            "Industry": "https://www.thehindu.com/business/Industry/feeder/default.rss",
            "Economy": "https://www.thehindu.com/business/Economy/feeder/default.rss",
            "Markets": "https://www.thehindu.com/business/markets/feeder/default.rss",
            "Life & Style": "https://www.thehindu.com/life-and-style/feeder/default.rss",
            "Fashion": "https://www.thehindu.com/life-and-style/fashion/feeder/default.rss",
            "Cricket": "https://www.thehindu.com/sport/cricket/feeder/default.rss",
            "Football": "https://www.thehindu.com/sport/football/feeder/default.rss",
            "Entertainment": "https://www.thehindu.com/entertainment/feeder/default.rss",
            "Movies": "https://www.thehindu.com/entertainment/movies/feeder/default.rss"
        }
    },
    "South China Morning Post": {
        "description": "Hong Kong-based English-language newspaper covering China and Asia",
        "image": "south_china_morning_post.jpg",
        "feeds": {
            "Business": "https://www.scmp.com/rss/92/feed/",
            "Companies": "https://www.scmp.com/rss/10/feed/",
            "Property": "https://www.scmp.com/rss/96/feed/",
            "Global Economy": "https://www.scmp.com/rss/12/feed/",
            "Tech": "https://www.scmp.com/rss/36/feed/",
            "Start-ups": "https://www.scmp.com/rss/318220/feed/",
            "Lifestyle": "https://www.scmp.com/rss/94/feed/",
            "Fashion & Luxury": "https://www.scmp.com/rss/28/feed/",
            "Books": "https://www.scmp.com/rss/25/feed/",
            "Arts & Entertainment": "https://www.scmp.com/rss/23/feed/",
            "Sport": "https://www.scmp.com/rss/95/feed/",
            "Soccer": "https://www.scmp.com/rss/40/feed/",
            "Travel": "https://www.scmp.com/rss/321721/feed/",
            "Business Analysis": "https://www.scmp.com/rss/323048/feed/"
        }
    },
    "Mint": {
        "description": "India’s premium business news publication",
        "image": "mint.jpg",
        "feeds": {
            "Companies": "https://www.livemint.com/rss/companies",
            "Politics": "https://www.livemint.com/rss/politics",
            "Science": "https://www.livemint.com/rss/science",
            "Industry": "https://www.livemint.com/rss/industry",
            "Education": "https://www.livemint.com/rss/education",
            "Sports": "https://www.livemint.com/rss/sports",
            "Technology": "https://www.livemint.com/rss/technology",
            "News": "https://www.livemint.com/rss/news",
            "Markets": "https://www.livemint.com/rss/markets",
            "AI": "https://www.livemint.com/rss/AI",
            "Insurance": "https://www.livemint.com/rss/insurance"
        }
    }
    
}


def get_current_time():
    """Get current UTC time in YYYY-MM-DD HH:MM:SS format"""
    utc_now = datetime.now(pytz.UTC)
    return utc_now.strftime("%Y-%m-%d %H:%M:%S")

def get_feed_parser(feed_url):
    """Fetch and parse RSS feed content"""
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
    }
    try:
        response = requests.get(feed_url, headers=headers, timeout=10)
        response.raise_for_status()

        feed = feedparser.parse(response.content)
        if not feed.entries:
            print(f"No entries found for URL: {feed_url}")
            return []

        articles = []
        for entry in feed.entries:
            # Get basic article info
            article = {
                'title': entry.get('title', 'No Title'),
                'link': entry.get('link', 'No Link'),
                'published': entry.get('published', get_current_time()),
                'summary': entry.get('summary', ''),
                'timestamp': datetime.now(pytz.UTC).isoformat()
            }
            
            # Try to get image if available
            if 'media_content' in entry:
                article['image'] = entry.media_content[0]['url']
            elif 'links' in entry:
                for link in entry.links:
                    if link.get('type', '').startswith('image/'):
                        article['image'] = link.href
                        break
            
            articles.append(article)

        return articles
    except Exception as e:
        print(f"Error fetching feed {feed_url}: {e}")
        return []

@app.route("/")
@login_required
def index():
    """Home page with newspaper sources"""
    return render_template(
        "index.html",
        sources=RSS_SOURCES
    )

@app.route("/<source>")
@login_required
def show_topics(source):
    """Show topics for selected news source"""
    if source not in RSS_SOURCES:
        return "Invalid News Source", 404
    
    return render_template(
        "topics.html",
        source=source,
        source_info=RSS_SOURCES[source],
        topics=RSS_SOURCES[source]["feeds"].keys()
    )

@app.route("/<source>/<topic>")
@login_required
def show_feed(source, topic):
    """Show articles for selected topic"""
    if source not in RSS_SOURCES or topic not in RSS_SOURCES[source]["feeds"]:
        return "Invalid Topic", 404
    
    url = RSS_SOURCES[source]["feeds"][topic]
    entries = get_feed_parser(url)
    
    # Add message if no entries found
    message = f"No entries found for {topic} in {source}" if not entries else None
    
    return render_template(
        "articles.html",
        source=source,
        topic=topic,
        entries=entries,
        message=message  # Pass the message to template
    )

@app.route("/summary")
@login_required
def article_summary():
    """Get article content and prepare for summary"""
    url = request.args.get("url")
    if not url:
        return render_template("summary.html", error="No article URL provided"), 400
    
    try:
        article = Article(url)
        article.download()
        article.parse()

        # Process article text
        raw_text = article.text.strip()
        
        # Remove repeated lines
        lines = raw_text.split('\n')
        seen = set()
        unique_lines = []
        for line in lines:
            cleaned_line = line.strip()
            if cleaned_line and cleaned_line not in seen:
                seen.add(cleaned_line)
                unique_lines.append(cleaned_line)

        # Format text
        cleaned_text = "\n".join(unique_lines)
        cleaned_text = re.sub(r'\n{2,}', '<br><br>', cleaned_text)
        cleaned_text = re.sub(r'(?<!<br>)\n(?!<br>)', ' ', cleaned_text)

        return render_template(
            "summary.html",
            content=cleaned_text,
            article_url=url,
            article_title=article.title
        )
    except Exception as e:
        print(f"Error in article_summary: {str(e)}")
        return render_template(
            "summary.html",
            error=f"Failed to fetch article summary: {str(e)}",
            article_url=url
        ), 500

def format_summary_as_points(summary_text):
    """Convert summary text into bullet points"""
    if not summary_text:
        return summary_text
    
    # Split text into sentences
    sentences = re.split(r'[.!?]+', summary_text)
    
    # Process each sentence into points
    all_points = []
    for sentence in sentences:
        sentence = sentence.strip()
        if sentence:
            # Split by conjunctions for more granular points
            sub_points = re.split(
                r'\s+(?:and|after|resulting in|leading to|causing|while|during)\s+',
                sentence,
                flags=re.IGNORECASE
            )
            all_points.extend(sub_points)
    
    # Format points
    formatted_points = []
    for point in all_points:
        point = point.strip()
        if point and len(point) > 5:
            point = re.sub(r'^[•\-\*]\s*', '', point)
            point = point[0].upper() + point[1:] if len(point) > 1 else point.upper()
            formatted_points.append(f"• {point}")
    
    return '\n'.join(formatted_points)

async def get_summary(article_url):
    """Generate article summary using crawl4ai"""
    print(f"Starting summarization for: {article_url}")
    
    try:
        # First, get the article content using newspaper3k
        article = Article(article_url)
        article.download()
        article.parse()
        
        if not article.text:
            return "Could not extract article content."

        # Truncate article text to approximately 4000 characters (roughly 1000 tokens)
        max_chars = 4000
        article_text = article.text[:max_chars]
        if len(article.text) > max_chars:
            article_text += "..."

        # Create a more concise prompt
        prompt = """Summarize this article in 4-5 key points. Format as JSON: {"summarized_text": ""}"""

        llm_strategy = LLMExtractionStrategy(
            llm_config=LLMConfig(
                provider="openai/gpt-4o-mini",  # Use 16k version for larger context
                api_token=os.getenv('OPENAI_API_KEY')
            ),
            schema=json.dumps(SummarySchema.model_json_schema()),  # Fixed deprecated warning
            extraction_type="schema",
            instruction=prompt,
            chunk_token_threshold=1000,  # Reduced token threshold
            overlap_rate=0.1,
            apply_chunking=True,
            input_format="markdown",
            extra_args={
                "temperature": 0.3,
                "max_tokens": 500,  # Reduced max tokens
                "top_p": 0.9
            }
        )

        crawl_config = CrawlerRunConfig(
            extraction_strategy=llm_strategy,
            cache_mode=CacheMode.BYPASS
        )

        browser_cfg = BrowserConfig(
            headless=True
        )

        async with AsyncWebCrawler(config=browser_cfg) as crawler:
            print("Starting crawl4ai processing...")
            
            # Create a simplified version of the article text
            processed_text = f"""
            Title: {article.title}

            {article_text}
            """
            
            result = await crawler.arun(
                url=article_url,
                config=crawl_config,
                content=processed_text
            )
            
            print(f"Crawl4ai result success: {result.success}")
            
            if result.success:
                try:
                    print(f"Raw extracted content: {result.extracted_content}")
                    
                    # Handle different response formats
                    if isinstance(result.extracted_content, str):
                        try:
                            extracted_data = json.loads(result.extracted_content)
                        except json.JSONDecodeError:
                            return format_summary_as_points(result.extracted_content)
                    else:
                        extracted_data = result.extracted_content

                    # Handle list response
                    if isinstance(extracted_data, list):
                        # Find first non-error response
                        for item in extracted_data:
                            if not item.get("error"):
                                extracted_data = item
                                break
                        else:
                            # If all items have errors, try to use the content directly
                            for item in extracted_data:
                                if item.get("content"):
                                    return format_summary_as_points(item["content"])
                            return "Could not generate a meaningful summary."
                    
                    # Check for error in response
                    if isinstance(extracted_data, dict):
                        if extracted_data.get("error"):
                            print(f"Error in response: {extracted_data}")
                            # Try to extract useful content even from error responses
                            if "content" in extracted_data:
                                content = extracted_data["content"]
                                if isinstance(content, str) and len(content) > 50:
                                    return format_summary_as_points(content)
                            return "Could not generate summary due to processing error."
                        elif "summarized_text" in extracted_data:
                            summary = extracted_data["summarized_text"]
                            if summary:
                                return format_summary_as_points(summary)
                    
                    return "Could not generate a meaningful summary."
                    
                except Exception as e:
                    print(f"Summary processing error: {str(e)}")
                    return f"Error processing summary: {str(e)}"
            else:
                print(f"Crawl4ai error: {result.error_message}")
                return f"Summary generation failed: {result.error_message}"
                
    except Exception as e:
        print(f"Summarization error: {str(e)}")
        return f"Failed to generate summary: {str(e)}"

def format_summary_as_points(summary_text):
    """Convert summary text into bullet points"""
    if not summary_text:
        return summary_text
    
    # If already in bullet points format, return as is
    if summary_text.strip().startswith("•"):
        return summary_text
    
    # Split text into sentences
    sentences = re.split(r'[.!?]+', summary_text)
    
    # Process each sentence into points
    formatted_points = []
    for sentence in sentences:
        sentence = sentence.strip()
        if sentence and len(sentence) > 5:
            # Clean up the sentence
            sentence = re.sub(r'^[•\-\*]\s*', '', sentence)
            sentence = sentence[0].upper() + sentence[1:] if len(sentence) > 1 else sentence.upper()
            formatted_points.append(f"• {sentence}")
    
    # Return formatted points
    return '\n'.join(formatted_points)

@app.route("/summarize", methods=["POST"])
@login_required
def summarize_text():
    url = request.form.get("url")
    print(f"Received URL: {url}")
    
    if not url:
        return jsonify({
            "success": False,
            "error": "No URL provided"
        }), 400
    
    try:
        summarized = asyncio.run(get_summary(url))
        
        if summarized and not any(summarized.startswith(prefix) for prefix in ["Failed", "Error", "No valid", "No summary", "Summarization failed"]):
            return jsonify({
                "success": True,
                "summary": summarized
            })
        else:
            return jsonify({
                "success": False,
                "error": summarized or "Failed to generate summary"
            }), 400
            
    except Exception as e:
        print(f"Summarization error: {str(e)}")
        return jsonify({
            "success": False,
            "error": f"Failed to generate summary: {str(e)}"
        }), 500

async def get_summary(article_url):
    """Generate article summary using crawl4ai"""
    print(f"Starting summarization for: {article_url}")
    
    try:
        # First get the article content using newspaper3k
        article = Article(article_url)
        article.download()
        article.parse()
        
        if not article.text:
            return "Could not extract article content."

        # Truncate article text to avoid token limits
        max_chars = 4000
        article_text = article.text[:max_chars]
        if len(article.text) > max_chars:
            article_text += "..."

        prompt = """ You are an AI assistant and your task is to summarize the article in few words.
        Output JSON format:
        {
        "summarized_text":""
        }
        """
        
        llm_strategy = LLMExtractionStrategy(
            llm_config=LLMConfig(
                provider="openai/gpt-4o-mini",
                api_token=os.getenv('OPENAI_API_KEY')
            ),
            schema=SummarySchema.model_json_schema(),  # Updated to avoid deprecation warning
            extraction_type="schema",
            instruction=prompt,
            chunk_token_threshold=1000,
            overlap_rate=0.0,
            apply_chunking=True,
            input_format="markdown",
            extra_args={"temperature": 0.0, "max_tokens": 800}
        )

        crawl_config = CrawlerRunConfig(
            extraction_strategy=llm_strategy,
            cache_mode=CacheMode.BYPASS
        )

        browser_cfg = BrowserConfig(headless=True)

        async with AsyncWebCrawler(config=browser_cfg) as crawler:
            result = await crawler.arun(
                url=article_url,
                config=crawl_config,
                content=article_text  # Pass the content directly
            )
            
            if result.success:
                try:
                    extracted_data = json.loads(result.extracted_content)
                    print(f"Extracted Data: {extracted_data}")
                    
                    # Handle multiple summaries
                    if extracted_data and len(extracted_data) > 0:
                        # Get all valid summaries
                        summaries = [item.get("summarized_text", "") for item in extracted_data if not item.get("error", False)]
                        
                        if summaries:
                            # Choose the longest summary
                            best_summary = max(summaries, key=len)
                            print(f"Selected Summary: {best_summary}")
                            
                            # Format as bullet points
                            formatted_summary = format_summary_as_points(best_summary)
                            print(f"Formatted Summary: {formatted_summary}")
                            return formatted_summary
                        else:
                            return "No valid summary found."
                    else:
                        return "No summary data available."
                        
                except Exception as e:
                    print(f"Error parsing summary: {e}")
                    return f"Failed to parse summary: {e}"
            else:
                return f"Summarization failed: {result.error_message}"
                
    except Exception as e:
        print(f"Summarization error: {str(e)}")
        return f"Failed to generate summary: {str(e)}"
    
@app.template_filter('format_date')
@login_required
def format_date(date_str):
    """Template filter to format dates"""
    try:
        # Parse various date formats
        for fmt in [
            "%a, %d %b %Y %H:%M:%S %z",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%d %H:%M:%S",
        ]:
            try:
                date_obj = datetime.strptime(date_str, fmt)
                return date_obj.strftime("%B %d, %Y %I:%M %p")
            except ValueError:
                continue
        return date_str
    except Exception:
        return date_str

if __name__ == "__main__":
    app.run(debug=True)