# ApiKeyRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**key_prefix** | **str** |  | 
**last_used_at** | **datetime** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**scopes** | **List[str]** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.api_key_read import ApiKeyRead

# TODO update the JSON string below
json = "{}"
# create an instance of ApiKeyRead from a JSON string
api_key_read_instance = ApiKeyRead.from_json(json)
# print the JSON string representation of the object
print(ApiKeyRead.to_json())

# convert the object into a dict
api_key_read_dict = api_key_read_instance.to_dict()
# create an instance of ApiKeyRead from a dict
api_key_read_from_dict = ApiKeyRead.from_dict(api_key_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


