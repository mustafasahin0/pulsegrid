# StatusArchiveMonth

One calendar month of the incident archive (incidents newest first).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**incidents** | [**List[StatusArchiveIncident]**](StatusArchiveIncident.md) |  | [optional] [default to []]
**month** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.status_archive_month import StatusArchiveMonth

# TODO update the JSON string below
json = "{}"
# create an instance of StatusArchiveMonth from a JSON string
status_archive_month_instance = StatusArchiveMonth.from_json(json)
# print the JSON string representation of the object
print(StatusArchiveMonth.to_json())

# convert the object into a dict
status_archive_month_dict = status_archive_month_instance.to_dict()
# create an instance of StatusArchiveMonth from a dict
status_archive_month_from_dict = StatusArchiveMonth.from_dict(status_archive_month_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


