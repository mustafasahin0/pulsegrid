# WebhookRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**events** | **List[str]** | Null means \&quot;all events\&quot; (legacy endpoint or explicit unsubscribe-all). | [optional] 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**max_attempts** | **int** |  | 
**name** | **str** |  | [optional] 
**org_id** | **int** |  | 
**secret_hint** | **str** |  | 
**url** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.webhook_read import WebhookRead

# TODO update the JSON string below
json = "{}"
# create an instance of WebhookRead from a JSON string
webhook_read_instance = WebhookRead.from_json(json)
# print the JSON string representation of the object
print(WebhookRead.to_json())

# convert the object into a dict
webhook_read_dict = webhook_read_instance.to_dict()
# create an instance of WebhookRead from a dict
webhook_read_from_dict = WebhookRead.from_dict(webhook_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


