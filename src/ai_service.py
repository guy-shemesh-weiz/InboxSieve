"""
AI Service for generating InboxSieve rules using OpenAI (ChatGPT).
"""

import os
import json
import pandas as pd
from openai import OpenAI
from typing import List, Dict, Any
import logging

logger = logging.getLogger(__name__)

class AIService:
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")
        if self.api_key:
            self.client = OpenAI(api_key=self.api_key)
            self.model = "gpt-4o"  # Or gpt-3.5-turbo if preferred for cost
        else:
            self.client = None

    def _prepare_context(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Summarize dataframe to give AI context without sending all data."""
        summary = {
            "total_emails": len(df),
            "existing_labels": [],
            "top_senders": []
        }
        
        if df.empty:
            return summary

        # Work on a copy to avoid side effects (mutating the global DF)
        local_df = df.copy()

        # 1. Existing Labels (to avoid creating duplicates or to allow 'exclude_label' logic)
        if "labels" in local_df.columns:
            all_labels = local_df["labels"].explode().dropna().unique().tolist()
            summary["existing_labels"] = [str(label) for label in all_labels]

        # 2. Rich Sender Analysis: Group by Sender -> Count + Sample Subjects
        if "sender" in local_df.columns and "subject" in local_df.columns:
            # Clean sender field slightly for better grouping
            local_df["clean_sender"] = local_df["sender"].fillna("").astype(str)
            
            # Group by sender, count, and take unique subjects
            grouped = local_df.groupby("clean_sender")["subject"].agg(['count', lambda x: list(x.dropna().unique())[:3]])
            grouped = grouped.sort_values('count', ascending=False).head(50)
            
            sender_data = []
            for sender, row in grouped.iterrows():
                sender_data.append({
                    "sender": sender,
                    "count": int(row['count']),
                    "sample_subjects": row['<lambda_0>']  # The list of up to 3 subjects
                })
            summary["top_senders"] = sender_data

        # 3. Size Statistics (for 'big mails' or 'cleanup' requests)
        if "size" in local_df.columns:
            # Convert size to numeric, coaxing errors to NaN and dropping them
            sizes = pd.to_numeric(local_df["size"], errors='coerce').dropna()
            if not sizes.empty:
                summary["size_stats"] = {
                    "min_bytes": int(sizes.min()),
                    "mean_bytes": int(sizes.mean()),
                    "max_bytes": int(sizes.max()),
                    "percentile_90_bytes": int(sizes.quantile(0.9)),
                    "total_bytes_sum": int(sizes.sum())
                }

        return summary
    
    def suggest_rules(self, df: pd.DataFrame, criteria: str) -> List[Dict[str, Any]]:
        if not self.client:
            raise ValueError("OPENAI_API_KEY not set. Please set it in your environment.")

        if df.empty:
            return []

        # Prepare context from DataFrame
        context = self._prepare_context(df)

        prompt = f"""
        You are an email organization assistant.
        The user wants to organize their inbox based on this request: "{criteria}"

        Here is a summary of the ACTUAL email data in their inbox:
        {json.dumps(context, indent=2)}

        CRITICAL INSTRUCTION:
        - Analyze the "top_senders" list and "size_stats" in the summary.
        - Create rules that SPECIFICALLY match the senders, subjects, or sizes found in the data that are relevant to the user's request.
        - Do NOT invent generic rules (e.g., don't just say 'from: newsletter') unless you see that pattern in the data.
        - Use "regex:" only if matching multiple specific senders or patterns found in the data.
        - If the user asks for "big" or "large" emails, look at "size_stats" (especially max or 90th percentile) to set a realistic "size_min". Don't set a threshold higher than the "max_bytes" in the data.
        - Prioritize rules that will likely catch emails (based on the counts and stats provided).

        Generate a list of rules in JSON format wrapped in a "rules" key.
        Structure:
        {{
          "rules": [
            {{
              "name": "Rule Name",
              "conditions": {{ ... }},
              "actions": [ ... ]
            }}
          ]
        }}
        
        Each rule must have:
        - "name": A short descriptive name.
        - "conditions": A dictionary of conditions.
          Supported keys: "from", "subject", "to", "body_contains", "has_label", "exclude_label", "mailbox", "size_min", "size_max".
          For text matching ("from", "subject", "body_contains"), use "regex:pattern" for regular expressions or plain text for substrings.
        - "actions": A list of actions.
          Supported types: "label" (requires "value"), "archive", "mark_read", "download", "delete", "spam".

        Example output:
        {{
          "rules": [
            {{
              "name": "Chase Bank",
              "conditions": {{ "from": "no.reply.alerts@chase.com", "subject": "Statement" }},
              "actions": [ {{ "type": "label", "value": "Finance" }}, {{ "type": "archive" }} ]
            }}
          ]
        }}

        Return ONLY the JSON object.
        """

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a helpful assistant that generates JSON email rules."},
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"}
            )
            text = response.choices[0].message.content

            data = json.loads(text)
            
            # 1. Best case: matches structure
            if isinstance(data, dict):
                if "rules" in data and isinstance(data["rules"], list):
                    return data["rules"]
                
                # 2. Fallback: Find first list value in dict
                for key, value in data.items():
                    if isinstance(value, list):
                        return value
                        
            # 3. Fallback: Top level list
            elif isinstance(data, list):
                return data
            
            return []

        except Exception:
            logger.exception("AI Generation Error")
            return []
