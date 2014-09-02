#!/usr/bin/env python

"""
NewsFeed

"""

__author__    = "Leandro Lourenco (leandro@parallaxis.com.br)"

import sys
assert sys.version >= '3.3', "This program does not work with older versions of Python.\
 Please install Python 3.3 or later."

import os, sys, time, string, re, webbrowser, pickle, signal, socket, urllib.request, urllib.error, urllib.parse, difflib
socket.setdefaulttimeout(20)
from hashlib import md5
from multiprocessing import Queue
from queue import Empty, Full
from html.entities import html5 as entdic
from html.parser import HTMLParser
import xmltodict
from boto3 import session
import xml
from bayesian import Bayes, classify

dynamodb = session.connect_to('dynamodb', region_name='sa-east-1')

def get_researches():
	result = dynamodb.scan(table_name='news_source', scan_filter={'type': {'AttributeValueList': [{'S':'Research'}], 'ComparisonOperator':'EQ'}})
	return result['Items']

def update_researches_model(researches):
	models = {}
	for research in researches:
		instances = {}
		#load all cases
		cases = dynamodb.query(table_name='news', index_name='source-date-index', key_conditions={'source': {'AttributeValueList': [{'S': research['name']['S']}], 'ComparisonOperator': 'EQ'}})
		cases = cases['Items']
		for c in cases:
			if 'real_label' in c:
				instances[c['real_label']['S']] = instances.get(c['real_label']['S'], [])
				instances[c['real_label']['S']].append(c['title']['S'] + ' - ' + c['description']['S'])
		# Use str.split to extract features/events/words from the corpus and build
		# the model.
		print(instances)
		model = Bayes.extract_events_odds(instances, str.split)
		research['model'] = model
		research['instances'] = instances
		"""
		All classes have same prior probability. It might be changed in the future for better tunning.
		"""
		research['bayes'] = Bayes({class_: 1.0 for class_ in instances})

"""
Still need to set Query_Filter to remove classified news
"""
def get_unclassfied_news(sources):
	unclassified = []
	for s in sources:
		u = dynamodb.query(table_name='news', index_name='source-date-index', key_conditions={'source': {'AttributeValueList': [{'S': s}], 'ComparisonOperator': 'EQ'}})
		unclassified.extend(u['Items'])
	return unclassified

def duplicate_entry_save_predictions(case):
	dynamodb.put_item(table_name='news', item=case)

def classify_news(unclassified, research):
	for case in unclassified:
		instance = case['title']['S'] + ' - ' + case['description']['S']
		#instance = case['title']['S']
		research['bayes'] = Bayes({class_: 1.0 for class_ in research['instances']})
		research['bayes'].update_from_events(instance.split(), research['model'])
		print(instance)
		most_likely = research['bayes'].most_likely()
		print('{}: {}'.format(most_likely, research['bayes'][most_likely]))

		case['link']['S'] = case['link']['S'] + '?' + research['name']['S']
		case['source']['S'] = research['name']['S']
		case['pred_label'] = {'S': most_likely}
		case['pred_prob'] = {'N': str(research['bayes'][most_likely])}
		duplicate_entry_save_predictions(case)
		#print(classify(instance, research['instances']))

def main():
	
	start = time.time()

	researches = get_researches()
	update_researches_model(researches)
	

	while (True):
		print('classifying news')

		for research in researches:
			unclassifiedNews = get_unclassfied_news(research['sources']['SS'])
			#print(unclassifiedNews)
			if unclassifiedNews:
				classify_news(unclassifiedNews, research)

		time.sleep(60)

		#Update all researches model every 60*30 seconds
		if (time.time() - start > 60*30):
			update_researches_model(researches)
			


if __name__ == '__main__':
	main()
